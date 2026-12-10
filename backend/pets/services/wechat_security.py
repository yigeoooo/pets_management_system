"""WeChat mini-program server APIs. Credentials and provider responses stay server-side."""

import base64
import hashlib
import hmac
import json
import struct
import time
from threading import Lock
from urllib.error import URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from Crypto.Cipher import AES
from Crypto.Util.Padding import unpad
from flask import current_app

from ..support import ApiError


class ProviderError(Exception):
    def __init__(self, message, code=None):
        super().__init__(message)
        self.code = code


def invoke(path, data, token=None):
    query = "?" + urlencode({"access_token": token}) if token else ""
    req = Request(
        "https://api.weixin.qq.com/" + path + query,
        json.dumps(data, ensure_ascii=False).encode(),
        {"Content-Type": "application/json"},
    )
    try:
        with urlopen(req, timeout=8) as response:
            result = json.load(response)
    except (URLError, OSError, ValueError):
        raise ProviderError("微信服务暂不可用") from None
    if not isinstance(result, dict) or result.get("errcode", 0) != 0:
        code = result.get("errcode") if isinstance(result, dict) else None
        raise ProviderError(f"微信接口异常（{code}）", code)
    return result


_token_lock = Lock()


def access_token():
    config = current_app.config
    with _token_lock:
        cached = current_app.extensions.get("wechat_access_token")
        if cached and time.monotonic() < cached[0]:
            return cached[1]
        if not config.get("WECHAT_APP_SECRET"):
            raise ProviderError("尚未配置微信凭据")
        result = invoke(
            "cgi-bin/stable_token",
            {
                "grant_type": "client_credential",
                "appid": config["WECHAT_APP_ID"],
                "secret": config["WECHAT_APP_SECRET"],
                "force_refresh": False,
            },
        )
        if not result.get("access_token"):
            raise ProviderError("微信令牌不可用")
        token = result["access_token"]
        current_app.extensions["wechat_access_token"] = (
            time.monotonic() + max(1, int(result.get("expires_in", 7200)) - 180),
            token,
        )
        return token


def verdict(data):
    if not isinstance(data, dict) or data.get("suggest") not in (
        "pass",
        "review",
        "risky",
    ):
        raise ProviderError("微信检测结果待复核")
    return data["suggest"]


def check_text(openid, text):
    result = invoke(
        "wxa/msg_sec_check",
        {"version": 2, "scene": 3, "openid": openid, "content": text},
        access_token(),
    )
    return verdict(result.get("result"))


def check_image(openid, url):
    result = invoke(
        "wxa/media_check_async",
        {"version": 2, "scene": 3, "openid": openid, "media_type": 2, "media_url": url},
        access_token(),
    )
    trace = result.get("trace_id")
    if not isinstance(trace, str) or not trace:
        raise ProviderError("微信未返回图片任务编号")
    return trace


def check_signature(args, encrypted=None):
    token = current_app.config.get("WECHAT_PUSH_TOKEN")
    timestamp, nonce = args.get("timestamp", ""), args.get("nonce", "")
    if not token or not timestamp or not nonce:
        raise ApiError("微信推送签名无效", 403)
    parts = [token, timestamp, nonce]
    if encrypted is not None:
        parts.append(encrypted)
    digest = hashlib.sha1("".join(sorted(parts)).encode()).hexdigest()
    if not hmac.compare_digest(
        digest, args.get("msg_signature" if encrypted is not None else "signature", "")
    ):
        raise ApiError("微信推送签名无效", 403)


def decrypt_event(args, encrypted):
    if not isinstance(encrypted, str) or not encrypted:
        raise ApiError("需要微信安全模式推送", 403)
    check_signature(args, encrypted)
    try:
        key = base64.b64decode(
            current_app.config["WECHAT_PUSH_AES_KEY"] + "=", validate=True
        )
        payload = unpad(
            AES.new(key, AES.MODE_CBC, key[:16]).decrypt(
                base64.b64decode(encrypted, validate=True)
            ),
            32,
        )
        size = struct.unpack(">I", payload[16:20])[0]
        if payload[20 + size :] != current_app.config["WECHAT_APP_ID"].encode():
            raise ValueError()
        return payload[20 : 20 + size].decode()
    except (KeyError, ValueError, struct.error):
        raise ApiError("微信推送解密失败", 403) from None
