"""Club meeting scheduling, using the school calendar."""
import calendar
from datetime import timedelta
from models import Club, ClubEvent, Event, Registration, EventChange
from extensions import db

REGULAR_TYPE = "Регулярная встреча клуба"
SPECIAL_TYPE = "Специальная встреча клуба"
CLUB_TYPES = {REGULAR_TYPE, SPECIAL_TYPE}
FREQUENCIES = {"daily": 1, "weekly": 7, "biweekly": 14, "triweekly": 21, "monthly": None}


def next_meeting(anchor, frequency, today):
    """First occurrence on or after today; monthly meetings keep their weekday."""
    if anchor >= today:
        return anchor
    interval = FREQUENCIES[frequency]
    if interval:
        return anchor + timedelta(days=((today - anchor).days + interval - 1) // interval * interval)
    # Repeat on the same ordinal weekday. A fifth weekday becomes the last
    # such weekday in months containing only four.
    ordinal = (anchor.day - 1) // 7
    year, month = today.year, today.month
    while True:
        first = anchor.replace(year=year, month=month, day=1)
        day = 1 + (anchor.weekday() - first.weekday()) % 7 + 7 * ordinal
        if day > calendar.monthrange(year, month)[1]:
            day -= 7
        candidate = first.replace(day=day)
        if candidate >= today:
            return candidate
        year, month = (year + 1, 1) if month == 12 else (year, month + 1)


def sync_regular_event(club, today):
    from models import EventNotice
    import json
    from datetime import date
    schedule = json.loads(club.schedule)
    link = ClubEvent.query.filter_by(club_id=club.id, kind="regular").first()
    event = db.session.get(Event, link.event_id) if link else None
    if not schedule:
        if event:
            event.regular = False
            event.status = "past"
            event.date = today.isoformat()
            db.session.delete(link)
        return
    presentation = club.presentation()
    values = {
        "card_color": presentation["card_color"], "card_emoji": presentation["card_emoji"],
        "title": ("Встреча клуба «" + club.name + "»")[:150],
        "summary": presentation["summary"], "description": club.description,
        "activity": schedule["activity"], "type": REGULAR_TYPE,
        "duration": schedule["duration"], "place": schedule["place"], "room": schedule["room"],
        "date": next_meeting(date.fromisoformat(schedule["anchor"]), schedule["frequency"], today).isoformat(),
        "time": schedule["time"], "end": schedule["end"], "regular": True,
        "organizer": club.name[:100], "contact": schedule["contact"],
        "image_url": club.image_url, "status": "approved", "moderation_comment": None,
    }
    if event:
        for field, value in values.items():
            setattr(event, field, value)
    else:
        event = Event(**values, creator_id=club.owner_id, count=1)
        db.session.add(event)
        db.session.flush()
        db.session.add_all([EventNotice(event_id=event.id,kind="publication"),
                            ClubEvent(event_id=event.id, club_id=club.id, kind="regular"),
                            Registration(event_id=event.id, user_id=club.owner_id)])


def suspend_club_events(club, comment):
    for link in ClubEvent.query.filter_by(club_id=club.id).all():
        event = db.session.get(Event, link.event_id)
        if event and event.status in {"approved", "pending"}:
            event.status = "revision"
            event.moderation_comment = comment
            change = db.session.get(EventChange, event.id)
            if change:
                db.session.delete(change)
