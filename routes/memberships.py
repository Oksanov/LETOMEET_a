"""Club applications are visible only to the applicant and club owner."""
from main import *


def membership_club(club_id):
    club = db.get_or_404(Club, club_id)
    return club


@app.route("/api/clubs/<int:club_id>/membership", methods=["GET", "POST", "DELETE"])
def club_membership(club_id):
    user = current_user()
    if not user:
        return jsonify(error="Необходимо войти"), 401
    club = membership_club(club_id)
    row = db.session.get(ClubMembership, (club_id, user.id))
    if request.method == "GET":
        return jsonify(membership=row.to_dict() if row else None)
    if request.method == "DELETE":
        if row:
            db.session.delete(row)
            db.session.commit()
        return jsonify(ok=True)
    if club.status != "approved" or not account_visible(club.owner_id) or club.owner_id == user.id:
        return jsonify(error="Присоединение к клубу недоступно"), 409
    data = request.get_json(silent=True) or {}
    contact = data.get("contact", "")
    if not isinstance(contact, str):
        return jsonify(error="Укажите Telegram или школьную почту"), 400
    contact = contact.strip()
    if not re.fullmatch(r"@[A-Za-z0-9_]{5,32}", contact):
        contact = normalize_email(contact)
        if not valid_letovo_email(contact):
            return jsonify(error="Укажите @ник Telegram или школьную почту"), 400
    if row and row.status == "approved":
        return jsonify(error="Вы уже в клубе"), 409
    if not row:
        row = ClubMembership(club_id=club_id,user_id=user.id)
        db.session.add(row)
    row.contact=contact
    row.status="pending"
    row.comment=None
    row.version=uuid.uuid4().hex
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return jsonify(error="Заявка уже существует. Обновите страницу."),409
    return jsonify(membership=row.to_dict())


@app.get("/api/clubs/<int:club_id>/applications")
def club_applications(club_id):
    user = current_user()
    club = membership_club(club_id)
    if not user or user.id != club.owner_id:
        return jsonify(error="Только представитель клуба может просматривать заявки"),403
    rows = ClubMembership.query.filter_by(club_id=club_id).filter(visible_accounts(ClubMembership.user_id)).all()
    return jsonify(applications=[row.to_dict() for row in rows])


@app.post("/api/clubs/<int:club_id>/applications/<int:user_id>")
def review_club_application(club_id,user_id):
    user = current_user()
    club = membership_club(club_id)
    if not user or user.id != club.owner_id:
        return jsonify(error="Доступ запрещён"),403
    row = db.session.get(ClubMembership,(club_id,user_id))
    data = request.get_json(silent=True) or {}
    status,comment=data.get("status"),data.get("comment","")
    if status not in ("approved","rejected") or not isinstance(comment,str) or len(comment)>2000 or (status=="rejected" and not comment.strip()):
        return jsonify(error="Укажите решение и комментарий"),400
    if not row or row.status!="pending" or row.version!=data.get("version") or not account_visible(user_id):
        return jsonify(error="Заявка недоступна или изменилась"),409
    changed=ClubMembership.query.filter_by(club_id=club_id,user_id=user_id,status="pending",version=row.version).update(
        {"status":status,"comment":comment.strip() or None,"version":uuid.uuid4().hex},synchronize_session=False)
    if not changed:
        db.session.rollback()
        return jsonify(error="Заявка изменилась"),409
    db.session.commit()
    return jsonify(ok=True)


@app.get("/api/me/club-memberships")
def my_club_memberships():
    user=current_user()
    if not user:
        return jsonify(error="Необходимо войти"),401
    rows=ClubMembership.query.filter_by(user_id=user.id).all()
    result=[]
    for row in rows:
        club = db.session.get(Club,row.club_id)
        if not club:
            continue
        visible = account_visible(club.owner_id) and club.status == "approved"
        result.append({**row.to_dict(), "club_name":club.name if visible else "Клуб недоступен", "club_visible":visible})
    return jsonify(memberships=result)
