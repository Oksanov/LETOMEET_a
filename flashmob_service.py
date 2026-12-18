"""Event tags: pending proposals never alter a published event's flashmob."""

from extensions import db
from models import EventFlashmob, Flashmob


def flashmob_tag(data, event_date, current=None, require_available=True):
    from main import school_today

    value = data.get("flashmob_id", current)
    if value in ("", None):
        return None
    if type(value) is not int:
        raise ValueError("Выберите флешмоб из списка")
    flashmob = db.session.get(Flashmob, value)
    if not flashmob or not flashmob.published:
        raise ValueError("Флешмоб недоступен. Выберите другой или снимите тег.")
    if not flashmob.starts <= event_date <= flashmob.ends:
        raise ValueError("Дата события должна входить в даты проведения флешмоба")
    if (
        require_available
        and flashmob.ends < school_today().isoformat()
        and value != current
    ):
        raise ValueError("Этот флешмоб уже прошёл")
    return value


def set_flashmob(event_id, flashmob_id):
    existing = db.session.get(EventFlashmob, event_id)
    if existing:
        if flashmob_id is None:
            db.session.delete(existing)
        else:
            existing.flashmob_id = flashmob_id
    elif flashmob_id is not None:
        db.session.add(EventFlashmob(event_id=event_id, flashmob_id=flashmob_id))
