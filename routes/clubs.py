"""Club applications, public pages and club moderation."""
from main import *
from club_service import FREQUENCIES, REGULAR_TYPE, sync_regular_event, suspend_club_events


def club_form(data, user, club=None):
    values = {}
    for field, maximum in (("name", 150), ("description", 4000)):
        value = data.get(field)
        if not isinstance(value, str) or not 1 <= len(value.strip()) <= maximum:
            return None, (jsonify(error=f"Заполните название и описание (до {maximum} символов)."), 400)
        values[field] = value.strip()
    for field in ("image_url", "banner_url"):
        value = data.get(field) or None
        if value:
            match = re.fullmatch(r"/media/([a-f0-9]{32})\.jpg", value) if isinstance(value, str) else None
            photo = db.session.get(EventImage, match.group(1)) if match else None
            if not photo or photo.user_id != user.id:
                return None, (jsonify(error="Загрузите своё изображение."), 400)
        values[field] = value
    defaults = club.presentation() if club else {}
    presentation = {}
    for field, limit, fallback in (
        ("creator_names", 5100, user.username), ("summary", 300, values["description"][:300]),
        ("card_color", 20, "cream"), ("card_emoji", 20, ""),
        ("activity", 100, ""), ("duration", 50, ""), ("place", 100, "")
    ):
        value = data.get(field, defaults.get(field, fallback))
        if not isinstance(value, str) or len(value.strip()) > limit:
            return None, (jsonify(error=f"Некорректное поле: {field}."), 400)
        presentation[field] = value.strip()
    if not presentation["creator_names"] or not presentation["summary"]:
        return None, (jsonify(error="Укажите имена создателей и краткое описание."), 400)
    if presentation["card_color"] not in {"cream", "blue", "green", "lavender", "peach", "pink", "burgundy", "dark"}:
        return None, (jsonify(error="Выберите цвет карточки."), 400)
    for key in ("activity", "duration", "place"):
        group = next(group for group in FILTER_GROUPS if group["key"] == key)
        if presentation[key] and presentation[key] not in group["options"]:
            return None, (jsonify(error="Выберите тег из списка."), 400)
    avatar = data.get("creator_avatar_url", defaults.get("creator_avatar_url")) or None
    if avatar:
        match = re.fullmatch(r"/media/([a-f0-9]{32})\.jpg", avatar) if isinstance(avatar, str) else None
        photo = db.session.get(EventImage, match.group(1)) if match else None
        if not photo or photo.user_id != user.id:
            return None, (jsonify(error="Загрузите изображение создателей клуба."), 400)
    presentation["creator_avatar_url"] = avatar
    organizers = data.get("organizers")
    if organizers is not None:
        if not isinstance(organizers, list) or not 1 <= len(organizers) <= 50:
            return None, (jsonify(error="Укажите от 1 до 50 организаторов."), 400)
        clean = []
        for item in organizers:
            name = item.get("name") if isinstance(item, dict) else None
            if not isinstance(name, str) or not 1 <= len(name.strip()) <= 100:
                return None, (jsonify(error="Укажите имя каждого организатора."), 400)
            url = item.get("avatar_url") or None
            if url:
                match = re.fullmatch(r"/media/([a-f0-9]{32})\.jpg", url) if isinstance(url, str) else None
                photo = db.session.get(EventImage, match.group(1)) if match else None
                if not photo or photo.user_id != user.id:
                    return None, (jsonify(error="Загрузите аватарку организатора."), 400)
            clean.append({"name": name.strip(), "avatar_url": url})
        presentation["organizers"] = clean
        presentation["creator_names"] = ", ".join(item["name"] for item in clean)
        presentation["creator_avatar_url"] = clean[0]["avatar_url"]
    elif club and "creator_names" not in data and "creator_avatar_url" not in data:
        presentation["organizers"] = defaults["organizers"]
    values["presentation"] = presentation
    frequency = data.get("frequency", "")
    if not isinstance(frequency, str):
        return None, (jsonify(error="Выберите периодичность."), 400)
    schedule = {}
    if frequency:
        if frequency not in FREQUENCIES:
            return None, (jsonify(error="Выберите периодичность."), 400)
        today = school_today()
        weekday = data.get("weekday")
        if frequency == "daily":
            anchor = today
        elif type(weekday) is int and 0 <= weekday <= 6:
            anchor = today + timedelta(days=(weekday - today.weekday()) % 7)
        else:
            return None, (jsonify(error="Выберите день недели."), 400)
        old_schedule = json.loads(club.schedule) if club else {}
        if old_schedule.get("frequency") == frequency and (frequency == "daily" or old_schedule.get("weekday") == weekday):
            anchor = datetime.strptime(old_schedule["anchor"], "%Y-%m-%d").date()
        meeting, error = event_form({
            "title": values["name"], "summary": values["description"][:300],
            "description": values["description"], "type": REGULAR_TYPE,
            "date": anchor.isoformat(), "time": data.get("time"), "end": data.get("end"),
            "activity": presentation["activity"], "duration": presentation["duration"],
            "place": presentation["place"], "room": data.get("room"),
            "organizer": values["name"][:100], "contact": data.get("contact"),
            "regular": True,
        }, user.id)
        if error:
            return None, error
        for field in ("activity", "duration", "place", "room", "time", "end", "contact"):
            schedule[field] = meeting[field]
        schedule.update(frequency=frequency, weekday=anchor.weekday(), anchor=anchor.isoformat())
    values["schedule"] = json.dumps(schedule, ensure_ascii=False)
    return values, None


@app.get("/api/clubs")
def list_clubs():
    return jsonify([club.to_dict() for club in Club.query.filter_by(status="approved").filter(visible_accounts(Club.owner_id)).order_by(Club.name).all()])


@app.get("/api/clubs/<int:club_id>")
def club_detail(club_id):
    club = db.get_or_404(Club, club_id)
    user = current_user()
    private = bool(user and (user.id == club.owner_id or user.role == "admin"))
    if (club.status != "approved" or not account_visible(club.owner_id)) and not private:
        return jsonify(error="Клуб ещё не опубликован."), 404
    result = club.to_dict(private=private)
    result["events"] = [event.to_dict() for event in Event.query.join(ClubEvent, ClubEvent.event_id == Event.id)
                        .filter(ClubEvent.club_id == club.id, Event.status == "approved")
                        .order_by(Event.date, Event.time).all()]
    return jsonify(result)


@app.get("/api/me/clubs")
def my_clubs():
    user = current_user()
    if not user:
        return jsonify(error="Необходимо войти."), 401
    return jsonify([club.to_dict(private=True) for club in Club.query.filter_by(owner_id=user.id).order_by(Club.id.desc()).all()])


@app.post("/api/clubs")
@app.put("/api/clubs/<int:club_id>")
def save_club(club_id=None):
    user = current_user()
    if not user:
        return jsonify(error="Необходимо войти."), 401
    club = db.get_or_404(Club, club_id) if club_id else None
    if club and club.owner_id != user.id:
        return jsonify(error="Доступ запрещён."), 403
    if club and club.status not in {"revision", "pending", "approved"}:
        return jsonify(error="Этот клуб нельзя редактировать."), 409
    values, error = club_form(request.get_json(silent=True) or {}, user, club)
    if error:
        return error
    presentation = None
    if club and club.status == "approved":
        values = {"change_payload": json.dumps(values, ensure_ascii=False), "change_state": "pending",
                  "change_comment": None, "version": uuid.uuid4().hex}
    else:
        presentation = values.pop("presentation")
        values.update(status="pending", moderation_comment=None, version=uuid.uuid4().hex)
    if club:
        changed = Club.query.filter_by(id=club.id, status=club.status, version=club.version).update(values, synchronize_session=False)
        if not changed:
            db.session.rollback()
            return jsonify(error="Заявка уже изменилась. Обновите страницу."), 409
    else:
        club = Club(owner_id=user.id, **values)
        db.session.add(club)
    if presentation is not None:
        db.session.flush()
        save_presentation(club, presentation)
    db.session.commit()
    return jsonify(club.to_dict(private=True)), 200 if club_id else 201


@app.get("/api/admin/clubs")
def admin_clubs():
    _, error = admin_required()
    if error:
        return error
    return jsonify([club.to_dict(private=True) for club in Club.query.order_by(Club.id.desc()).all()])


@app.post("/api/admin/clubs/<int:club_id>/moderate")
def moderate_club(club_id):
    _, error = admin_required()
    if error:
        return error
    club = Club.query.filter_by(id=club_id).with_for_update().first_or_404()
    data = request.get_json(silent=True) or {}
    destination = data.get("status")
    if data.get("change") is True:
        return moderate_club_change(club, data)
    if destination not in ("approved", "revision", "rejected") or club.status not in {"pending", "approved"} or (destination == "approved" and club.status != "pending"):
        return jsonify(error="Недоступное решение."), 409
    comment = data.get("comment", "")
    if not isinstance(comment, str) or len(comment) > 2000 or (destination != "approved" and not comment.strip()):
        return jsonify(error="Укажите комментарий до 2000 символов."), 400
    if data.get("version") != club.version:
        return jsonify(error="Заявка изменилась. Обновите страницу."), 409
    changed = Club.query.filter_by(id=club.id, status=club.status, version=club.version).update(
        {"status": destination, "version": uuid.uuid4().hex, "moderation_comment": comment.strip() or None,
         "change_payload": None, "change_state": None, "change_comment": None},
        synchronize_session=False)
    if not changed:
        db.session.rollback()
        return jsonify(error="Заявка изменилась. Обновите страницу."), 409
    db.session.refresh(club)
    if destination == "approved":
        sync_regular_event(club, school_today())
    else:
        suspend_club_events(club, "Клуб снят с публикации. " + comment.strip())
    db.session.commit()
    return jsonify(club.to_dict(private=True))


def save_presentation(club, presentation):
    stored = db.session.get(ClubPresentation, club.id)
    if not stored:
        stored = ClubPresentation(club_id=club.id)
        db.session.add(stored)
    stored.payload = json.dumps(presentation, ensure_ascii=False)


def moderate_club_change(club, data):
    destination = data.get("status")
    comment = data.get("comment", "")
    if club.status != "approved" or club.change_state != "pending" or destination not in ("approved", "revision", "rejected"):
        return jsonify(error="Нет изменений, ожидающих модерации."), 409
    if data.get("version") != club.version:
        return jsonify(error="Заявка изменилась. Обновите страницу."), 409
    if not isinstance(comment, str) or len(comment) > 2000 or (destination != "approved" and not comment.strip()):
        return jsonify(error="Укажите комментарий до 2000 символов."), 400
    presentation = None
    if destination == "approved":
        values = json.loads(club.change_payload)
        presentation = values.pop("presentation", None)
        values.update(change_payload=None, change_state=None, change_comment=None)
    else:
        values = {"change_state": destination, "change_comment": comment.strip()}
    values["version"] = uuid.uuid4().hex
    changed = Club.query.filter_by(id=club.id, status="approved", change_state="pending", version=club.version).update(
        values, synchronize_session=False)
    if not changed:
        db.session.rollback()
        return jsonify(error="Заявка изменилась. Обновите страницу."), 409
    db.session.refresh(club)
    if destination == "approved":
        if presentation is not None:
            save_presentation(club, presentation)
            db.session.flush()
        sync_regular_event(club, school_today())
    db.session.commit()
    return jsonify(club.to_dict(private=True))
