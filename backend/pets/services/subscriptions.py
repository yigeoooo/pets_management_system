import json
import re
from datetime import timedelta

from flask import current_app
from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert

from ..database import session
from ..models import Profile, User, WechatSubscription
from ..support import ApiError
from . import wechat_security as wx
from .common import now


def templates():
    raw = current_app.config.get("WECHAT_SUBSCRIBE_TEMPLATES")
    if not raw:
        return {}
    configured = json.loads(raw)
    result = {}
    for kind in ("message", "like", "comment"):
        entry = configured.get(kind)
        if entry and entry.get("id") and all(
            re.fullmatch(r"thing[1-9]\d*", entry.get(key, "")) for key in ("actor", "content")
        ) and entry["actor"] != entry["content"]:
            result[kind] = entry
    return result


def authorize(user, accepted):
    allowed = {entry["id"] for entry in templates().values()}
    if not isinstance(accepted, list) or len(accepted) > 3 or any(
        not isinstance(item, str) or item not in allowed for item in accepted
    ):
        raise ApiError("提醒模板无效")
    for item in set(accepted):
        session().execute(insert(WechatSubscription).values(
            user_id=user, template_id=item
        ).on_conflict_do_nothing())


def enqueue(repo, kind, recipient, actor, page, content):
    template = templates().get(kind)
    if not template or recipient == actor:
        return
    name = repo.get(Profile, actor).nickname
    payload = {
        "page": page,
        "data": {
            template["actor"]: {"value": name[:20]},
            template["content"]: {"value": content[:20]},
        },
    }
    repo.session.execute(update(WechatSubscription).where(
        WechatSubscription.user_id == recipient,
        WechatSubscription.template_id == template["id"],
        WechatSubscription.event_data.is_(None),
    ).values(event_data=payload))


def deliver_one():
    db = session()
    job = db.scalar(select(WechatSubscription).where(
        WechatSubscription.event_data.is_not(None),
        WechatSubscription.available_at <= now(),
    ).order_by(WechatSubscription.available_at, WechatSubscription.id)
      .limit(1).with_for_update(skip_locked=True))
    if job is None:
        db.rollback()
        return False
    user = db.get(User, job.user_id)
    try:
        if not user.ban_reason:
            wx.invoke("cgi-bin/message/subscribe/send", {
                "touser": user.openid,
                "template_id": job.template_id,
                **job.event_data,
            }, wx.access_token())
    except wx.ProviderError as exc:
        current_app.logger.warning("微信订阅消息 %s 发送失败 %s", job.id, exc)
        if exc.code not in (40003, 40037, 43101, 47003, 41030) and job.attempts < 2:
            job.attempts += 1
            job.available_at = now() + timedelta(minutes=job.attempts)
            db.commit()
            return True
    db.delete(job)
    db.commit()
    return True
