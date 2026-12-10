from datetime import UTC, datetime

from flask import current_app
from sqlalchemy import String, cast, select

from ..models import Notice, User
from ..support import ApiError, uuid


def now():
    return datetime.now(UTC)


def moderator_ids():
    configured = [value.strip() for value in current_app.config.get("MODERATOR_USER_IDS", "").split(",") if value.strip()]
    return select(User.id).where(
        User.ban_reason.is_(None),
        User.moderator.is_(True) | cast(User.id, String).in_(configured),
    )


def photos(repo, user, data, limit, existing=()):
    values = data.get("media_ids", [])
    if not isinstance(values, list) or len(values) > limit:
        raise ApiError(f"最多添加 {limit} 张图片")
    ids = [uuid(value) for value in values]
    if len(ids) != len(set(ids)):
        raise ApiError("存在重复的图片")
    needed = set(ids) - set(existing)
    if needed and not repo.owns_media(user, needed):
        raise ApiError("图片不存在或无法使用")
    return ids


def notify(repo, user, recipient, kind, post=None, *, message=None, comment=None, conversation=None):
    if recipient != user:
        repo.add(
            Notice,
            recipient_id=recipient,
            actor_id=user,
            kind=kind,
            post_id=post,
            message_id=message,
            comment_id=comment,
            conversation_id=conversation,
        )
