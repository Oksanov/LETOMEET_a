"""Published flashmobs, drafts and versioned coauthor proposals."""

import json
import re
import uuid
from datetime import datetime, timedelta

from flask import abort, jsonify, request

from extensions import db
from main import admin_required, app, current_user, normalize_email, school_today
from models import (
    Event,
    EventFlashmob,
    Flashmob,
    FlashmobAuthor,
    FlashmobProposal,
    NotificationInterest,
    User,
    visible_accounts,
)


def flashmob_fields(data):
    values = {}
    for key, limit in (("name", 150), ("organizer", 200), ("description", 6000)):
        field = data.get(key)
        if not isinstance(field, str) or not 1 <= len(field.strip()) <= limit:
            raise ValueError("Заполните название, организаторов и описание")
        values[key] = field.strip()
    for key in ("starts", "ends"):
        field = data.get(key)
        if not isinstance(field, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", field):
            raise ValueError("Укажите обе даты проведения")
        datetime.strptime(field, "%Y-%m-%d")
        values[key] = field
    if values["starts"] > values["ends"]:
        raise ValueError("Дата окончания должна быть не раньше начала")
    tags = data.get("tags", [])
    if (
        not isinstance(tags, list)
        or len(tags) > 12
        or any(
            not isinstance(tag, str) or not 1 <= len(tag.strip()) <= 60 for tag in tags
        )
    ):
        raise ValueError("Можно добавить до 12 тегов, до 60 символов каждый")
    values["tags_json"] = json.dumps(
        list(dict.fromkeys(tag.strip() for tag in tags)), ensure_ascii=False
    )
    return values


def proposal_dict(row):
    fields = json.loads(row.payload)
    fields["tags"] = json.loads(fields.pop("tags_json"))
    author = db.session.get(User, row.author_id)
    return {
        "flashmob_id": row.flashmob_id,
        "author_id": row.author_id,
        "author": author.username if author else "",
        "changes": fields,
        "status": row.status,
        "comment": row.comment,
        "version": row.version,
    }


def flashmob_for_user(item, user):
    author = db.session.get(FlashmobAuthor, (item.id, user.id))
    private = user.role == "admin" or bool(author)
    if not item.published and not private:
        abort(404, "Флешмоб недоступен")
    result = item.to_dict()
    result["can_propose"] = bool(author)
    result["today"] = school_today().isoformat()
    result["following"] = (
        db.session.get(NotificationInterest, (user.id, "flashmob", str(item.id)))
        is not None
    )
    if private:
        own = db.session.get(FlashmobProposal, (item.id, user.id))
        result["proposal"] = proposal_dict(own) if own else None
    return result


@app.get("/api/flashmob-filters")
def flashmob_filter_options():
    today = school_today().isoformat()
    rows = Flashmob.query.filter(
        Flashmob.published.is_(True), Flashmob.ends >= today
    ).order_by(Flashmob.starts, Flashmob.id)
    return jsonify(
        today=today,
        flashmobs=[
            {
                "id": row.id,
                "name": row.name,
                "starts": row.starts,
                "ends": row.ends,
                "published": True,
            }
            for row in rows
        ],
    )


@app.get("/api/flashmobs")
def list_flashmobs():
    user = current_user()
    if not user:
        return jsonify(error="Зарегистрируйтесь, чтобы увидеть."), 401
    cutoff = (school_today() - timedelta(days=30)).isoformat()
    rows = (
        Flashmob.query.filter(
            db.or_(
                db.and_(Flashmob.published.is_(True), Flashmob.ends >= cutoff),
                Flashmob.id.in_(
                    db.select(FlashmobAuthor.flashmob_id).where(
                        FlashmobAuthor.user_id == user.id
                    )
                ),
            )
        )
        .order_by(Flashmob.starts, Flashmob.id)
        .all()
    )
    return jsonify(
        today=school_today().isoformat(),
        flashmobs=[flashmob_for_user(row, user) for row in rows],
    )


@app.get("/api/flashmobs/<int:flashmob_id>")
def flashmob_detail(flashmob_id):
    user = current_user()
    if not user:
        return jsonify(error="Зарегистрируйтесь, чтобы увидеть."), 401
    item = db.get_or_404(Flashmob, flashmob_id)
    result = flashmob_for_user(item, user)
    result["events"] = (
        [
            {
                "id": event.id,
                "title": event.title,
                "date": event.date,
                "time": event.time,
            }
            for event in Event.query.join(EventFlashmob)
            .filter(
                EventFlashmob.flashmob_id == item.id,
                Event.status == "approved",
                visible_accounts(Event.creator_id),
            )
            .order_by(Event.date, Event.time)
        ]
        if item.published
        else []
    )
    return jsonify(result)


@app.get("/api/admin/flashmobs")
def admin_flashmobs():
    _, error = admin_required()
    if error:
        return error
    rows = Flashmob.query.order_by(Flashmob.starts, Flashmob.id).all()
    result = []
    for row in rows:
        item = row.to_dict()
        item["authors"] = [
            email
            for (email,) in db.session.query(User.email)
            .join(FlashmobAuthor, FlashmobAuthor.user_id == User.id)
            .filter(FlashmobAuthor.flashmob_id == row.id)
        ]
        result.append(item)
    return jsonify(
        today=school_today().isoformat(),
        flashmobs=result,
        proposals=[
            proposal_dict(row)
            for row in FlashmobProposal.query.order_by(FlashmobProposal.flashmob_id)
        ],
    )


@app.post("/api/admin/flashmobs")
@app.put("/api/admin/flashmobs/<int:flashmob_id>")
def save_flashmob(flashmob_id=None):
    _, error = admin_required()
    if error:
        return error
    data = request.get_json(silent=True) or {}
    try:
        values = flashmob_fields(data)
    except ValueError as exc:
        return jsonify(error=str(exc)), 400
    emails = data.get("authors", [])
    if (
        not isinstance(emails, list)
        or len(emails) > 20
        or any(not isinstance(e, str) for e in emails)
    ):
        return jsonify(error="Укажите до 20 школьных адресов соавторов"), 400
    emails = {normalize_email(e) for e in emails if e.strip()}
    authors = User.query.filter(User.email.in_(emails)).all()
    if len(authors) != len(emails):
        return jsonify(error="Сначала соавторы должны зарегистрироваться на сайте"), 400
    published = data.get("published", False)
    if type(published) is not bool:
        return jsonify(error="Укажите статус публикации"), 400
    version = uuid.uuid4().hex
    if flashmob_id is None:
        item = Flashmob(**values, published=published, version=version)
        db.session.add(item)
        db.session.flush()
        flashmob_id = item.id
    else:
        db.get_or_404(Flashmob, flashmob_id)
        changed = Flashmob.query.filter_by(
            id=flashmob_id, version=data.get("version")
        ).update(
            {**values, "published": published, "version": version},
            synchronize_session=False,
        )
        if not changed:
            db.session.rollback()
            return jsonify(error="Флешмоб изменился. Обновите страницу."), 409
        FlashmobAuthor.query.filter_by(flashmob_id=flashmob_id).delete(
            synchronize_session=False
        )
    db.session.add_all(
        FlashmobAuthor(flashmob_id=flashmob_id, user_id=author.id) for author in authors
    )
    db.session.commit()
    return jsonify(id=flashmob_id)


@app.post("/api/flashmobs/<int:flashmob_id>/proposal")
def propose_flashmob_change(flashmob_id):
    user = current_user()
    if not user or not db.session.get(FlashmobAuthor, (flashmob_id, user.id)):
        return jsonify(error="Правки может предложить соавтор"), 403
    item = db.get_or_404(Flashmob, flashmob_id)
    data = request.get_json(silent=True) or {}
    if item.version != data.get("version"):
        return jsonify(error="Флешмоб изменился. Откройте свежую версию."), 409
    try:
        values = flashmob_fields(data)
    except ValueError as exc:
        return jsonify(error=str(exc)), 400
    row = db.session.get(FlashmobProposal, (flashmob_id, user.id))
    if not row:
        row = FlashmobProposal(flashmob_id=flashmob_id, author_id=user.id)
        db.session.add(row)
    row.payload = json.dumps(values, ensure_ascii=False)
    row.base_version = item.version
    row.version = uuid.uuid4().hex
    row.status = "pending"
    row.comment = None
    db.session.commit()
    return jsonify(ok=True)


@app.post("/api/admin/flashmobs/<int:flashmob_id>/proposals/<int:author_id>")
def review_flashmob(flashmob_id, author_id):
    _, error = admin_required()
    if error:
        return error
    row = db.get_or_404(FlashmobProposal, (flashmob_id, author_id))
    data = request.get_json(silent=True) or {}
    status, comment = data.get("status"), data.get("comment", "")
    if (
        status not in ("approved", "rejected")
        or not isinstance(comment, str)
        or len(comment) > 2000
        or (status == "rejected" and not comment.strip())
    ):
        return jsonify(error="Укажите решение и причину отклонения"), 400
    if row.status != "pending" or row.version != data.get("version"):
        return jsonify(error="Заявка была изменена"), 409
    changed = FlashmobProposal.query.filter_by(
        flashmob_id=flashmob_id,
        author_id=author_id,
        version=row.version,
        status="pending",
    ).update(
        {
            "status": status,
            "comment": comment.strip() or None,
            "version": uuid.uuid4().hex,
        },
        synchronize_session=False,
    )
    if not changed:
        db.session.rollback()
        return jsonify(error="Заявка была изменена"), 409
    if status == "approved":
        if not db.session.get(FlashmobAuthor, (flashmob_id, author_id)):
            db.session.rollback()
            return jsonify(error="Автор больше не является соавтором"), 409
        changed = Flashmob.query.filter_by(
            id=flashmob_id, version=row.base_version
        ).update(
            {**json.loads(row.payload), "version": uuid.uuid4().hex, "published": True},
            synchronize_session=False,
        )
        if not changed:
            db.session.rollback()
            return jsonify(
                error="Флешмоб изменился после подачи правки. Попросите соавтора отправить её заново."
            ), 409
    db.session.commit()
    return jsonify(ok=True)
