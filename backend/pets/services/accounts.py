import json
import re
import secrets
from datetime import UTC, datetime, timedelta
from urllib.error import URLError
from urllib.parse import urlencode
from urllib.request import urlopen

from flask import current_app

from ..models import Block, Friendship, LoginSession, Profile
from ..repositories.accounts import AccountRepository
from ..repositories.base import fields
from ..support import ApiError, string, token_hash, uuid


def exchange_code(code):
    app_id = current_app.config.get("WECHAT_APP_ID")
    secret = current_app.config.get("WECHAT_APP_SECRET")
    if not app_id or not secret:
        raise ApiError("微信登录尚未配置", 503)
    query = urlencode(
        {
            "appid": app_id,
            "secret": secret,
            "js_code": code,
            "grant_type": "authorization_code",
        }
    )
    try:
        with urlopen(
            f"https://api.weixin.qq.com/sns/jscode2session?{query}", timeout=6
        ) as response:
            result = json.load(response)
    except (URLError, TimeoutError, ValueError):
        raise ApiError("微信登录服务暂时不可用", 502) from None
    if not result.get("openid") or result.get("errcode"):
        kind = result.get("errcode")
        if kind in (40013, 40125, 41002, 41004):
            raise ApiError("微信登录配置有误", 503)
        raise ApiError("微信登录凭证失效，请重试", 401)
    return result["openid"]


class Accounts:
    def __init__(self, repo: AccountRepository):
        self.repo = repo

    def logout(self, token):
        self.repo.remove(LoginSession, token_hash(token))

    def search(self, user, query):
        return self.repo.search(user, query)

    def login(self, data):
        local_name = data.get("local_name")
        if local_name is not None:
            if (
                current_app.config["APP_ENV"] != "local"
                or str(current_app.config.get("LOCAL_LOGIN")).lower() != "true"
            ):
                raise ApiError("请使用微信登录", 403)
            if not isinstance(local_name, str) or not re.fullmatch(
                r"[A-Za-z0-9_-]{1,24}", local_name
            ):
                raise ApiError("测试账号请使用字母、数字、下划线或连字符")
            openid = f"local:{local_name}"
            nickname = local_name
        else:
            openid = exchange_code(string(data, "code", 256, required=True))
            nickname = "新用户"

        key = self.repo.login_user(openid, nickname)
        token = secrets.token_urlsafe(32)
        expires = datetime.now(UTC) + timedelta(days=14)
        self.repo.add(
            LoginSession, token_hash=token_hash(token), user_id=key, expires_at=expires
        )
        return {"token": token, "user_id": key, "expires_at": expires}

    def profile(self, user):
        return fields(
            self.repo.get(Profile, user),
            "user_id",
            "nickname",
            "bio",
            "city",
            "avatar_id",
            "accepts_strangers",
        )

    def edit(self, user, data):
        avatar = uuid(data["avatar_id"]) if data.get("avatar_id") else None
        if avatar and not self.repo.owns_media(user, [avatar]):
            raise ApiError("头像不存在或无法使用")
        if not isinstance(data.get("accepts_strangers"), bool):
            raise ApiError("请选择是否接收陌生人私信")
        profile = self.repo.get(Profile, user)
        profile.nickname = string(data, "nickname", 30, True)
        profile.bio = string(data, "bio", 500)
        profile.city = string(data, "city", 50)
        profile.avatar_id = avatar
        profile.accepts_strangers = data["accepts_strangers"]
        return self.profile(user)

    def public(self, user, peer):
        profile = self.repo.get(Profile, peer)
        if not profile:
            raise ApiError("该用户不存在", 404)
        relation = self.repo.get(Friendship, tuple(sorted((user, peer))))
        return dict(
            fields(profile, "user_id", "nickname", "avatar_id", "bio", "city"),
            friend_status=relation.status if relation else None,
            requester_id=relation.requester_id if relation else None,
            blocked_by_me=bool(self.repo.get(Block, (user, peer))),
        )
