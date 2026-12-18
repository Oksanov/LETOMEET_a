"""Browser device subscriptions and notification preferences."""

import json
import os
import secrets

import click
from flask import jsonify, request, send_from_directory

from extensions import db
from main import FILTER_GROUPS, app, current_user
from models import (
    BrowserSubscription,
    Event,
    Flashmob,
    NotificationInterest,
    Registration,
    account_visible,
)
from push_service import dispatch_push, endpoint_key, push_config, valid_subscription


@app.get("/push-worker.js")
def push_worker():
    return send_from_directory(app.static_folder, "push-worker.js", max_age=0)


@app.get("/api/me/notifications")
def notification_preferences():
    user = current_user()
    if not user:
        return jsonify(error="Войдите в аккаунт"), 401
    public, private, subject = push_config()
    rows = NotificationInterest.query.filter_by(user_id=user.id).all()
    follows = []
    for row in rows:
        if row.kind == "flashmob":
            item = db.session.get(Flashmob, int(row.value))
            if item and item.published:
                follows.append({"id": item.id, "name": item.name})
    return jsonify(
        public_key=public if private and subject else "",
        tags=[row.value for row in rows if row.kind == "tag"],
        events=[int(row.value) for row in rows if row.kind == "event"],
        flashmobs=follows,
    )


@app.put("/api/me/notifications/tags")
def save_notification_tags():
    user = current_user()
    if not user:
        return jsonify(error="Войдите в аккаунт"), 401
    tags = (request.get_json(silent=True) or {}).get("tags")
    allowed = {
        group["key"] + ":" + tag
        for group in FILTER_GROUPS
        if group["key"] in ("activity", "type", "duration")
        for tag in group["options"]
    }
    if (
        not isinstance(tags, list)
        or len(tags) > len(allowed)
        or any(not isinstance(tag, str) or tag not in allowed for tag in tags)
    ):
        return jsonify(error="Выберите теги из списка"), 400
    selected = set(tags)
    rows = NotificationInterest.query.filter_by(user_id=user.id, kind="tag").all()
    old = {row.value for row in rows}
    for row in rows:
        if row.value not in selected:
            db.session.delete(row)
    db.session.add_all(
        NotificationInterest(user_id=user.id, kind="tag", value=value)
        for value in selected - old
    )
    db.session.commit()
    return jsonify(ok=True)


@app.route("/api/me/notifications/device", methods=["POST", "DELETE"])
def notification_device():
    user = current_user()
    if not user:
        return jsonify(error="Войдите в аккаунт"), 401
    data = request.get_json(silent=True) or {}
    endpoint = data.get("endpoint")
    if not isinstance(endpoint, str) or len(endpoint) > 2048:
        return jsonify(error="Некорректная подписка браузера"), 400
    key = endpoint_key(endpoint)
    row = db.session.get(BrowserSubscription, key)
    if request.method == "DELETE":
        if row and row.user_id == user.id:
            db.session.delete(row)
            db.session.commit()
        return jsonify(ok=True)
    if not all(push_config()):
        return jsonify(error="Отправка уведомлений пока не настроена"), 503
    if not valid_subscription(data):
        return jsonify(error="Сервис уведомлений этого браузера не поддерживается"), 400
    if not row:
        row = BrowserSubscription(endpoint_key=key, user_id=user.id)
        db.session.add(row)
    row.user_id = user.id
    row.payload = json.dumps(
        {"endpoint": endpoint, "keys": {k: data["keys"][k] for k in ("auth", "p256dh")}}
    )
    db.session.commit()
    return jsonify(ok=True)


@app.route("/api/me/notifications/<kind>/<int:target_id>", methods=["PUT", "DELETE"])
def notification_follow(kind, target_id):
    user = current_user()
    if not user:
        return jsonify(error="Войдите в аккаунт"), 401
    if kind not in ("flashmob", "event"):
        return jsonify(error="Недоступная подписка"), 404
    row = db.session.get(NotificationInterest, (user.id, kind, str(target_id)))
    if request.method == "DELETE":
        if row:
            db.session.delete(row)
    else:
        if kind == "flashmob":
            item = db.session.get(Flashmob, target_id)
            active = item and item.published
        else:
            item = db.session.get(Event, target_id)
            active = (
                item
                and item.status == "approved"
                and account_visible(item.creator_id)
                and Registration.query.filter_by(
                    user_id=user.id, event_id=target_id
                ).first()
            )
        if not active:
            return jsonify(error="Подписка недоступна"), 404
        if not row:
            db.session.add(
                NotificationInterest(user_id=user.id, kind=kind, value=str(target_id))
            )
    db.session.commit()
    return jsonify(following=request.method == "PUT")


@app.post("/api/maintenance/notifications")
def scheduled_notifications():
    secret = os.environ.get("CRON_SECRET")
    if not secret or not secrets.compare_digest(
        request.headers.get("Authorization", ""), "Bearer " + secret
    ):
        return jsonify(error="Доступ запрещён"), 403
    return jsonify(dispatch_push(limit=8))


@app.cli.command("send-notifications")
def notify_command():
    click.echo(json.dumps(dispatch_push()))


@app.cli.command("generate-push-keys")
def generate_push_keys():
    import base64

    from cryptography.hazmat.primitives import serialization
    from py_vapid import Vapid

    keys = Vapid()
    keys.generate_keys()
    private = keys.private_key.private_numbers().private_value.to_bytes(32, "big")
    public = keys.public_key.public_bytes(
        serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint
    )
    for name, value in (("VAPID_PUBLIC_KEY", public), ("VAPID_PRIVATE_KEY", private)):
        click.echo(name + "=" + base64.urlsafe_b64encode(value).decode().rstrip("="))
