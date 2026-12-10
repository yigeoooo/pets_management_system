from datetime import date
from functools import lru_cache, wraps
from time import time
from hashlib import sha256
from uuid import UUID

from flask import current_app, g, request, url_for
from itsdangerous import URLSafeTimedSerializer

from .database import session
from .repositories.accounts import AccountRepository


class ApiError(Exception):
    def __init__(self, message, status=400):
        super().__init__(message)
        self.status = status


def body():
    value = request.get_json(silent=True)
    if not isinstance(value, dict):
        raise ApiError("请输入有效的 JSON")
    return value


def string(data, key, length, required=False, *, preserve_spacing=False):
    value = data.get(key, "")
    if not isinstance(value, str) or "\0" in value:
        raise ApiError(f"{key} 格式错误")
    if preserve_spacing:
        value = value.replace("\r\n", "\n").replace("\r", "\n")
    else:
        value = value.strip()
    if len(value) > length or (required and not value):
        raise ApiError(f"{key} 内容为空或过长")
    return value


def choice(data, key, allowed, default=None):
    value = data.get(key, default)
    if value not in allowed:
        raise ApiError(f"{key} 选项无效")
    return value


def integer(value):
    if type(value) not in (int, str):
        raise ApiError("无效的编号")
    try:
        value = int(value)
    except ValueError as error:
        raise ApiError("无效的编号") from error
    if not 0 < value < 2**63:
        raise ApiError("无效的编号")
    return value


def uuid(value):
    if not isinstance(value, str):
        raise ApiError("无效的文件或消息编号")
    try:
        return UUID(value)
    except ValueError as error:
        raise ApiError("无效的文件或消息编号") from error


def birthday(value):
    if value in (None, ""):
        return None
    try:
        result = date.fromisoformat(value)
    except (ValueError, TypeError) as error:
        raise ApiError("出生日期格式错误") from error
    if result > date.today():
        raise ApiError("出生日期不能晚于今天")
    return result


def cursor(parameter="before", default=2**63 - 1):
    value = request.args.get(parameter)
    return integer(value) if value is not None else default


def token_hash(token):
    return sha256(token.encode()).digest()


def authenticated(function):
    @wraps(function)
    def decorated(*args, **kwargs):
        kind, _, token = request.headers.get("Authorization", "").partition(" ")
        if kind != "Bearer" or not token:
            raise ApiError("请先登录", 401)
        user = AccountRepository(session()).token_owner(token_hash(token))
        if user is None:
            raise ApiError("登录已过期", 401)
        from .models import User

        account = session().get(User, user)
        if account.ban_reason and request.endpoint not in {
            "accounts.me",
            "accounts.logout",
            "content.notices",
            "content.unread",
            "content.delete_notice",
        }:
            raise ApiError("账号已封禁：" + account.ban_reason, 403)
        g.user_id = user
        g.session_token = token
        return function(*args, **kwargs)

    return decorated


def optional_authenticated(function):
    signed_in = authenticated(function)

    @wraps(function)
    def decorated(*args, **kwargs):
        if request.headers.get("Authorization", "").strip() not in ("", "Bearer"):
            return signed_in(*args, **kwargs)
        g.user_id = 0
        return function(*args, **kwargs)

    return decorated


def media_signer():
    return URLSafeTimedSerializer(current_app.secret_key, salt="pet-social-image")


@lru_cache(maxsize=4096)
def image_signature(secret, media_id, post, version, period):
    # Reuse a URL briefly so repeat list requests can hit the device HTTP cache.
    claims = media_id if post is None else {"media": media_id, "post": post, "version": version}
    return URLSafeTimedSerializer(secret, salt="pet-social-image").dumps(claims)


def image_url(media_id, post=None, version=None):
    if media_id is None:
        return None
    return url_for(
        "resources.image",
        signature=image_signature(current_app.secret_key, str(media_id), post, version, int(time()) // 300),
    )


def present(records):
    for record in records:
        if "media_ids" in record:
            record["images"] = [
                image_url(image, record.get("image_post"), record.get("image_version"))
                for image in record["media_ids"]
            ]
        if "evidence_media_ids" in record:
            record["evidence_images"] = [image_url(image) for image in record.pop("evidence_media_ids")]
        if "public_media_ids" in record:
            record["public_images"] = [
                image_url(image) for image in record.pop("public_media_ids")
            ]
        for column in ("avatar_id", "peer_avatar_id", "cover_id"):
            if column in record:
                record[column.replace("_id", "_url")] = image_url(record[column])
    return records
