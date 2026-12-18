"""Deliver browser pushes from a scheduled worker, never from a page request."""

import base64
import hashlib
import json
import os
import re
from datetime import datetime, timedelta, timezone
from urllib.parse import urlsplit

from sqlalchemy.exc import IntegrityError

from extensions import db
from models import (
    BrowserSubscription,
    Event,
    EventFlashmob,
    EventNotice,
    Flashmob,
    NotificationInterest,
    PushReceipt,
    account_visible,
)

MOSCOW = timezone(timedelta(hours=3))
PUSH_HOSTS = {
    "fcm.googleapis.com",
    "updates.push.services.mozilla.com",
    "web.push.apple.com",
    "wns2-par02p.notify.windows.com",
}


def push_config():
    return (
        os.environ.get("VAPID_PUBLIC_KEY", "").strip(),
        os.environ.get("VAPID_PRIVATE_KEY", "").strip(),
        os.environ.get("VAPID_SUBJECT", "").strip(),
    )


def valid_subscription(data):
    if not isinstance(data, dict):
        return False
    endpoint = data.get("endpoint")
    if (
        not isinstance(endpoint, str)
        or len(endpoint) > 2048
        or any(ord(c) <= 32 for c in endpoint)
    ):
        return False
    try:
        url = urlsplit(endpoint)
        host = url.hostname or ""
        allowed = host in PUSH_HOSTS or host.endswith(
            (".push.apple.com", ".notify.windows.com")
        )
        if (
            url.scheme != "https"
            or not allowed
            or url.port not in (443, None)
            or url.username
            or url.password
            or url.fragment
        ):
            return False
        keys = data.get("keys")
        if not isinstance(keys, dict):
            return False
        for key, length in (("p256dh", 65), ("auth", 16)):
            value = keys.get(key)
            if (
                not isinstance(value, str)
                or not re.fullmatch(r"[A-Za-z0-9_-]+={0,2}", value)
                or len(value) > 100
            ):
                return False
            decoded = base64.urlsafe_b64decode(value + "=" * ((-len(value)) % 4))
            if len(decoded) != length or (key == "p256dh" and decoded[0] != 4):
                return False
    except (ValueError, TypeError):
        return False
    return True


def endpoint_key(endpoint):
    return hashlib.sha256(endpoint.encode()).hexdigest()


def event_interests(event):
    return {f"{key}:{getattr(event, key)}" for key in ("activity", "type", "duration")}


def _recipient_ids(event, notice=None):
    if notice is None:
        return {
            row.user_id
            for row in NotificationInterest.query.filter_by(
                kind="event", value=str(event.id)
            )
        }
    interests = NotificationInterest.query.filter(
        NotificationInterest.since <= notice.created
    )
    flashmob = (
        db.session.get(Flashmob, notice.flashmob_id) if notice.flashmob_id else None
    )
    link = (
        db.session.get(EventFlashmob, event.id)
        if flashmob and flashmob.published
        else None
    )
    flashmob_match = (
        NotificationInterest.value == str(flashmob.id)
        if link and link.flashmob_id == flashmob.id
        else db.false()
    )
    query = interests.filter(
        db.or_(
            db.and_(
                NotificationInterest.kind == "event",
                NotificationInterest.value == str(event.id),
            ),
            db.and_(
                NotificationInterest.kind == "tag",
                NotificationInterest.value.in_(event_interests(event))
                if notice.kind == "publication"
                else db.false(),
            ),
            db.and_(NotificationInterest.kind == "flashmob", flashmob_match),
        )
    )
    return {row.user_id for row in query}


def _deliver(event, message_key, title, recipient_ids, transport, remaining):
    attempts = sent = 0
    payload = json.dumps(
        {
            "title": title,
            "body": event.title,
            "url": f"/events/{event.id}",
            "tag": message_key,
        },
        ensure_ascii=False,
    )
    for device in BrowserSubscription.query.filter(
        BrowserSubscription.user_id.in_(recipient_ids)
    ).all():
        if attempts >= remaining:
            break
        if db.session.get(PushReceipt, (device.endpoint_key, message_key)):
            continue
        receipt = PushReceipt(endpoint_key=device.endpoint_key, message_key=message_key)
        db.session.add(receipt)
        # Unique claim prevents overlapping workers from sending the same message.
        try:
            db.session.commit()
        except IntegrityError:
            db.session.rollback()
            continue
        attempts += 1
        status = transport(json.loads(device.payload), payload)
        if status in (404, 410):
            db.session.delete(device)
        elif not 200 <= status < 300:
            db.session.delete(receipt)
        else:
            sent += 1
        db.session.commit()
    return attempts, sent


def dispatch_push(limit=30, transport=None, now=None):
    """Retry transient errors at the next scheduled run; expire stale messages."""
    now = now or datetime.now(MOSCOW)
    utc_now = now.astimezone(timezone.utc).replace(tzinfo=None)
    if transport is None:
        _, private, subject = push_config()
        if not private or not subject:
            return {"sent": 0, "configured": False}
        import requests
        from pywebpush import WebPushException, webpush

        class PushSession(requests.Session):
            def post(self, url, **kwargs):
                return super().post(url, **{**kwargs, "allow_redirects": False})

        def transport(subscription, payload):
            if not valid_subscription(subscription):
                return 410
            try:
                with PushSession() as session:
                    response = webpush(
                        subscription_info=subscription,
                        data=payload,
                        vapid_private_key=private,
                        vapid_claims={"sub": subject},
                        ttl=3600,
                        timeout=4,
                        requests_session=session,
                    )
                return response.status_code
            except WebPushException as error:
                return error.response.status_code if error.response is not None else 0
            except (requests.RequestException, ValueError):
                return 0

    from main import maintain_events

    maintain_events(today=now.date())
    attempts = sent = 0
    cutoff = utc_now - timedelta(days=7)
    EventNotice.query.filter(EventNotice.created < cutoff).delete(
        synchronize_session=False
    )
    PushReceipt.query.filter(PushReceipt.created < utc_now - timedelta(days=10)).delete(
        synchronize_session=False
    )
    db.session.commit()
    today = now.date().isoformat()
    for event in Event.query.filter(
        Event.status == "approved",
        Event.date >= today,
        Event.date <= (now + timedelta(hours=1)).date().isoformat(),
    ):
        if attempts >= limit:
            break
        try:
            starts = datetime.fromisoformat(event.date + "T" + event.time).replace(
                tzinfo=MOSCOW
            )
        except ValueError:
            continue
        if now < starts <= now + timedelta(hours=1) and account_visible(
            event.creator_id
        ):
            used, count = _deliver(
                event,
                f"reminder:{event.id}:{event.date}:{event.time}",
                "Событие начнётся в течение часа",
                _recipient_ids(event),
                transport,
                limit - attempts,
            )
            attempts += used
            sent += count
    for notice in EventNotice.query.order_by(EventNotice.created.desc()):
        if attempts >= limit:
            break
        event = db.session.get(Event, notice.event_id)
        if (
            not event
            or event.status != "approved"
            or event.date < today
            or not account_visible(event.creator_id)
        ):
            continue
        title = (
            "Новое событие LETOMEET"
            if notice.kind == "publication"
            else "Событие LETOMEET обновилось"
        )
        used, count = _deliver(
            event,
            notice.id,
            title,
            _recipient_ids(event, notice),
            transport,
            limit - attempts,
        )
        attempts += used
        sent += count
    return {"sent": sent, "attempts": attempts, "configured": True}
