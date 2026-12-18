"""SQLAlchemy models used by LETOMEET."""
from datetime import datetime, timezone
import json
import uuid

from extensions import db

class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)

    username = db.Column(
        db.String(80),
        nullable=False
    )

    email = db.Column(
        db.String(150),
        unique=True,
        nullable=False
    )

    role = db.Column(
        db.String(20),
        nullable=False,
        default="user"
    )

    created_at = db.Column(
        db.DateTime,
        default=lambda: datetime.now(timezone.utc)
    )

    def to_dict(self):
        profile = db.session.get(Profile, self.id)
        appearance = db.session.get(ProfileAppearance, self.id)
        review = db.session.get(AccountModeration, self.id)
        return {
            "id": self.id,
            "username": self.username,
            "email": self.email,
            "avatar_url": (profile.avatar_url if profile else None),
            "banner_url": (profile.banner_url if profile else None),
            "role": self.role,
            "account_status": review.status if review else "approved",
            "account_comment": review.comment if review else None,
            "account_version": review.version if review else None,
            "avatar_color": appearance.avatar_color if appearance else "#e3cd86",
            "banner_color": appearance.banner_color if appearance else "#e3cd86"
        }

class Profile(db.Model):
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), primary_key=True)
    avatar_url = db.Column(db.String(500), nullable=True)
    banner_url = db.Column(db.String(500), nullable=True)

class ProfileAppearance(db.Model):
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), primary_key=True)
    avatar_color = db.Column(db.String(7), nullable=False, default="#e3cd86")
    banner_color = db.Column(db.String(7), nullable=False, default="#e3cd86")

class AuthCode(db.Model):
    id = db.Column(db.Integer, primary_key=True)

    email = db.Column(
        db.String(150),
        nullable=False
    )

    username = db.Column(
        db.String(80),
        nullable=True
    )

    purpose = db.Column(
        db.String(20),
        nullable=False
    )

    code_hash = db.Column(
        db.String(255),
        nullable=False
    )

    expires_at = db.Column(
        db.DateTime,
        nullable=False
    )

    created_at = db.Column(
        db.DateTime,
        default=lambda: datetime.now(timezone.utc)
    )

class Event(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    creator_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=True)
    title = db.Column(db.String(150), nullable=False)
    summary = db.Column(db.String(300), nullable=True)
    description = db.Column(db.Text, nullable=False)
    activity = db.Column(db.String(100), nullable=False)
    type = db.Column(db.String(100), nullable=False)
    duration = db.Column(db.String(50), nullable=False)
    place = db.Column(db.String(100), nullable=False)
    room = db.Column(db.String(100), nullable=False)
    date = db.Column(db.String(20), nullable=False)
    time = db.Column(db.String(10), nullable=False)
    end = db.Column(db.String(10), nullable=False)
    regular = db.Column(db.Boolean, default=False)
    organizer = db.Column(db.String(100), nullable=False)
    count = db.Column(db.Integer, default=0)
    chat = db.Column(db.String(200), default="")
    contact = db.Column(db.String(200), default="")
    status = db.Column(db.String(20), nullable=False, default="pending")
    moderation_comment = db.Column(db.Text, nullable=True)
    image_url = db.Column(db.String(500), nullable=True)
    card_color = db.Column(db.String(20), nullable=False, default="cream")
    card_emoji = db.Column(db.String(20), nullable=True)
    tagline = db.Column(db.String(80), nullable=True)

    def to_dict(self, include_changes=False):
        """Converts the SQL row into a regular dictionary for the API responses"""
        result = {
            "id": self.id,
            "title": self.title,
            "creator_id": self.creator_id,
            "summary": self.summary,
            "description": self.description,
            "activity": self.activity,
            "type": self.type,
            "duration": self.duration,
            "place": self.place,
            "room": self.room,
            "date": self.date,
            "time": self.time,
            "end": self.end,
            "regular": self.regular,
            "organizer": self.organizer,
            "count": max(0, (self.count or 0) - Registration.query.filter_by(event_id=self.id).filter(~visible_accounts(Registration.user_id)).count()),
            "account_hidden": not account_visible(self.creator_id),
            "chat": self.chat,
            "contact": self.contact,
            "status": self.status,
            "moderation_comment": self.moderation_comment,
            "image_url": self.image_url,
            "card_color": self.card_color,
            "card_emoji": self.card_emoji,
            "tagline": self.tagline
        }

        link = db.session.get(ClubEvent, self.id)
        if link:
            club = db.session.get(Club, link.club_id)
            if club:
                presentation = club.presentation()
                result.update(club_id=club.id, club_name=club.name, club_kind=link.kind,
                              club_creator_names=presentation["creator_names"], club_organizers=presentation["organizers"],
                              club_creator_avatar_url=presentation["creator_avatar_url"], club_image_url=club.image_url,
                              club_frequency=json.loads(club.schedule).get("frequency") if link.kind == "regular" else None)

        tag = db.session.get(EventFlashmob, self.id)
        flashmob = db.session.get(Flashmob, tag.flashmob_id) if tag else None
        if flashmob and (flashmob.published or include_changes):
            result.update(flashmob_id=flashmob.id, flashmob_name=flashmob.name)

        if include_changes:
            change = db.session.get(EventChange, self.id)
            result["pending_changes"] = json.loads(change.payload) if change else None
            proposed = result["pending_changes"]
            if proposed is not None and "flashmob_id" in proposed:
                proposed_flashmob = db.session.get(Flashmob, proposed["flashmob_id"]) if proposed["flashmob_id"] else None
                proposed["flashmob_name"] = proposed_flashmob.name if proposed_flashmob else None
            result["change_id"] = change.version if change else None
            result["change_status"] = change.state if change else None
            result["change_comment"] = change.comment if change else None
        return result

class EventChange(db.Model):
    event_id = db.Column(db.Integer, db.ForeignKey("event.id"), primary_key=True)
    payload = db.Column(db.Text, nullable=False)
    version = db.Column(db.String(32), nullable=False, default=lambda: uuid.uuid4().hex)
    state = db.Column(db.String(20), nullable=False, default="pending")
    comment = db.Column(db.Text, nullable=True)

class Registration(db.Model):
    id = db.Column(db.Integer, primary_key=True)

    user_id = db.Column(
        db.Integer,
        db.ForeignKey("user.id"),
        nullable=False
    )

    event_id = db.Column(
        db.Integer,
        db.ForeignKey("event.id"),
        nullable=False
    )

    created_at = db.Column(
        db.DateTime,
        default=lambda: datetime.now(timezone.utc)
    )

class SecurityCounter(db.Model):
    key = db.Column(db.String(240), primary_key=True)
    count = db.Column(db.Integer, default=0)
    reset = db.Column(db.DateTime, nullable=False)

class EventImage(db.Model):
    id = db.Column(db.String(32), primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    data = db.Column(db.LargeBinary, nullable=False)
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))

class Comment(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    event_id = db.Column(db.Integer, db.ForeignKey("event.id"), nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    body = db.Column(db.String(2000), nullable=False)
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc).replace(tzinfo=None))

class Club(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    owner_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False, index=True)
    name = db.Column(db.String(150), nullable=False)
    description = db.Column(db.Text, nullable=False)
    image_url = db.Column(db.String(500))
    banner_url = db.Column(db.String(500))
    schedule = db.Column(db.Text, nullable=False, default="{}")
    status = db.Column(db.String(20), nullable=False, default="pending")
    moderation_comment = db.Column(db.Text)
    version = db.Column(db.String(32), nullable=False, default=lambda: uuid.uuid4().hex)
    change_payload = db.Column(db.Text)
    change_state = db.Column(db.String(20))
    change_comment = db.Column(db.Text)

    def presentation(self):
        stored = db.session.get(ClubPresentation, self.id)
        schedule = json.loads(self.schedule)
        owner = db.session.get(User, self.owner_id)
        defaults = {"creator_names": owner.username if owner else "", "creator_avatar_url": None, "card_color": "cream", "card_emoji": "",
                    "activity": schedule.get("activity", ""), "duration": schedule.get("duration", ""),
                    "place": schedule.get("place", ""), "summary": self.description[:300]}
        if stored:
            defaults.update(json.loads(stored.payload))
        if not defaults.get("organizers"):
            names = [name.strip() for name in defaults["creator_names"].split(",") if name.strip()]
            defaults["organizers"] = [{"name": name, "avatar_url": defaults["creator_avatar_url"] if i == 0 else None}
                                      for i,name in enumerate(names)]
        return defaults

    def to_dict(self, private=False):
        owner = db.session.get(User, self.owner_id)
        result = {
            "id": self.id, "owner_id": self.owner_id,
            "representative": owner.username if owner else "",
            "name": self.name, "description": self.description,
            "image_url": self.image_url, "banner_url": self.banner_url,
            "schedule": json.loads(self.schedule), "status": self.status,
            "account_hidden": not account_visible(self.owner_id),
        }
        result.update(self.presentation())
        if not private:
            result["schedule"].pop("contact", None)
        else:
            result.update(version=self.version, moderation_comment=self.moderation_comment,
                          pending_changes=json.loads(self.change_payload) if self.change_payload else None,
                          change_status=self.change_state, change_comment=self.change_comment)
        return result


class ClubEvent(db.Model):
    """Association keeps existing event table and its data intact."""
    event_id = db.Column(db.Integer, db.ForeignKey("event.id"), primary_key=True)
    club_id = db.Column(db.Integer, db.ForeignKey("club.id"), nullable=False, index=True)
    kind = db.Column(db.String(20), nullable=False)


class ClubPresentation(db.Model):
    """Additional club card and tag settings, kept separate for existing databases."""
    club_id = db.Column(db.Integer, db.ForeignKey("club.id"), primary_key=True)
    payload = db.Column(db.Text, nullable=False)

class AccountModeration(db.Model):
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), primary_key=True)
    status = db.Column(db.String(20), nullable=False, default="pending")
    comment = db.Column(db.Text)
    version = db.Column(db.String(32), nullable=False, default=lambda: uuid.uuid4().hex)


def account_visible(user_id):
    if user_id is None:
        return True
    review = db.session.get(AccountModeration, user_id)
    return not review or review.status == "approved"


def visible_accounts(column):
    """Existing accounts without a review row are considered approved."""
    return ~column.in_(db.select(AccountModeration.user_id).where(AccountModeration.status != "approved")) | column.is_(None)


class ClubMembership(db.Model):
    club_id = db.Column(db.Integer, db.ForeignKey("club.id"), primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), primary_key=True)
    contact = db.Column(db.String(200), nullable=False)
    status = db.Column(db.String(20), nullable=False, default="pending")
    comment = db.Column(db.Text)
    version = db.Column(db.String(32), nullable=False, default=lambda: uuid.uuid4().hex)

    def to_dict(self):
        user = db.session.get(User, self.user_id)
        return {"club_id": self.club_id, "user_id": self.user_id, "username": user.username if user else "",
                "status": self.status, "contact": self.contact, "comment": self.comment, "version": self.version}

class Flashmob(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(150), nullable=False)
    organizer = db.Column(db.String(200), nullable=False)
    description = db.Column(db.Text, nullable=False)
    starts = db.Column(db.String(10), nullable=False)
    ends = db.Column(db.String(10), nullable=False)
    tags_json = db.Column(db.Text, nullable=False, default="[]")
    published = db.Column(db.Boolean, nullable=False, default=False)
    version = db.Column(db.String(32), nullable=False, default=lambda: uuid.uuid4().hex)

    def to_dict(self):
        return {"id": self.id, "name": self.name, "organizer": self.organizer,
                "description": self.description, "starts": self.starts, "ends": self.ends,
                "tags": json.loads(self.tags_json), "published": self.published, "version": self.version}


class FlashmobAuthor(db.Model):
    flashmob_id = db.Column(db.Integer, db.ForeignKey("flashmob.id"), primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), primary_key=True)


class FlashmobProposal(db.Model):
    flashmob_id = db.Column(db.Integer, db.ForeignKey("flashmob.id"), primary_key=True)
    author_id = db.Column(db.Integer, db.ForeignKey("user.id"), primary_key=True)
    payload = db.Column(db.Text, nullable=False)
    base_version = db.Column(db.String(32), nullable=False)
    version = db.Column(db.String(32), nullable=False, default=lambda: uuid.uuid4().hex)
    status = db.Column(db.String(20), nullable=False, default="pending")
    comment = db.Column(db.Text)


class EventFlashmob(db.Model):
    event_id = db.Column(db.Integer, db.ForeignKey("event.id"), primary_key=True)
    flashmob_id = db.Column(db.Integer, db.ForeignKey("flashmob.id"), nullable=False, index=True)


class NotificationInterest(db.Model):
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), primary_key=True)
    kind = db.Column(db.String(20), primary_key=True)
    value = db.Column(db.String(200), primary_key=True)
    since = db.Column(db.DateTime, nullable=False, default=lambda: datetime.now(timezone.utc).replace(tzinfo=None))


class BrowserSubscription(db.Model):
    endpoint_key = db.Column(db.String(64), primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False, index=True)
    payload = db.Column(db.Text, nullable=False)


class EventNotice(db.Model):
    id = db.Column(db.String(32), primary_key=True, default=lambda: uuid.uuid4().hex)
    event_id = db.Column(db.Integer, nullable=False, index=True)
    kind = db.Column(db.String(20), nullable=False)
    flashmob_id = db.Column(db.Integer)
    created = db.Column(db.DateTime, nullable=False, default=lambda: datetime.now(timezone.utc).replace(tzinfo=None))


class PushReceipt(db.Model):
    endpoint_key = db.Column(db.String(64), primary_key=True)
    message_key = db.Column(db.String(100), primary_key=True)
    created = db.Column(db.DateTime, nullable=False, default=lambda: datetime.now(timezone.utc).replace(tzinfo=None))
