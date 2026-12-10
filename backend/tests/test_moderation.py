import base64
import hashlib
import json
import struct
from datetime import timedelta
from uuid import uuid4

from Crypto.Cipher import AES
from Crypto.Util.Padding import pad
from sqlalchemy import select

from pets.admin import set_role
from pets.database import session
from pets.models import Submission
from pets.moderation_worker import run_one
from pets.services import wechat_security as wx
from pets.services.common import now


def grant(app, admin):
    with app.app_context():
        set_role(admin.id, True)


def test_admin_lifecycle(app, actors):
    author, guest, admin = actors
    grant(app, admin)
    assert admin.call("GET", "/me")["can_moderate"]
    assert not guest.call("GET", "/me")["can_moderate"]
    for path in ["/moderation/users", "/moderation/posts", "/moderation/history"]:
        guest.call("GET", path, status=403)
    pid = author.call(
        "POST", "/posts", {"title": "冬日", "media_ids": [author.photo()]}
    )["id"]
    image = guest.call("GET", f"/posts/{pid}")["images"][0]

    root_comment = author.call("POST", f"/posts/{pid}/comments", {"body": "晒太阳"})["id"]
    guest.call("POST", f"/posts/{pid}/comments", {"body": "好可爱", "parent_id": root_comment})
    user_path = f"/moderation/users/{author.id}"
    detail_path = f"/moderation/posts/{pid}"
    for path in (user_path, user_path + "/posts", user_path + "/comments",
                 detail_path, detail_path + "/comments"):
        guest.call("GET", path, status=403)
    assert admin.call("GET", user_path)["user_id"] == author.id
    account = author.call("GET", "/me")["account_number"]
    assert [u["id"] for u in admin.call("GET", f"/moderation/users?q={account}")["items"]] == [author.id]
    assert admin.call("GET", "/moderation/users?q=unknown-account")["items"] == []
    assert admin.call("GET", user_path + "/posts")["items"][0]["id"] == pid
    assert [c["id"] for c in admin.call("GET", user_path + "/comments")["items"]] == [root_comment]
    assert not admin.call("GET", user_path + f"/comments?before={root_comment}")["items"]
    assert admin.call("GET", detail_path + "/comments")["items"][0]["parent_id"] == root_comment
    for size in ("card", "avatar"):
        first = guest.client.get(image + "?size=" + size)
        assert first.status_code == 200 and first.mimetype == "image/webp"
        assert first.data == guest.client.get(image + "?size=" + size).data
    assert guest.client.get(image + "?size=other").status_code == 400

    def operate(decision):
        row = next(
            p for p in admin.call("GET", "/moderation/posts")["items"] if p["id"] == pid
        )
        data = {
            "decision": decision,
            "reason": "复核记录",
            "version": row["decision_version"],
        }
        guest.call("PUT", f"/moderation/posts/{pid}", data, 403)
        admin.call("PUT", f"/moderation/posts/{pid}", data)
        admin.call("PUT", f"/moderation/posts/{pid}", data, 409)

    operate("close")
    assert author.call("GET", "/notifications")["items"][0]["detail"].endswith(
        "已关闭。复核记录"
    )
    guest.call("GET", f"/posts/{pid}", status=404)
    assert admin.call("GET", detail_path)["closed"]
    assert len(admin.call("GET", detail_path + "/comments")["items"]) == 2
    assert guest.client.get(image + "?size=card").status_code == 404
    assert guest.client.get(image).status_code == 404
    guest.call("POST", f"/posts/{pid}/comments", {"body": "hi"}, 404)
    operate("restore")
    assert guest.call("GET", f"/posts/{pid}")["title"] == "冬日"
    guest.call(
        "POST", "/reports", {"kind": "post", "target_id": pid, "reason": "审核证据"}
    )
    report = next(
        r for r in admin.call("GET", "/moderation")["items"] if r["post_id"] == pid
    )
    assert report["content"] == "冬日" and report["images"]
    admin.call(
        "PUT", f"/moderation/{report['id']}", {"decision": "hide", "reason": "举报成立"}
    )
    assert "举报" in guest.call("GET", "/notifications")["items"][0]["detail"]
    assert "举报成立" in author.call("GET", "/notifications")["items"][0]["detail"]
    author.call("DELETE", f"/posts/{pid}")
    admin.call(
        "PUT",
        f"/moderation/posts/{pid}",
        {"decision": "restore", "reason": "测试", "version": 1},
        409,
    )


def test_ban_unban_and_role_revocation(app, actors):
    author, guest, admin = actors
    grant(app, admin)
    path = f"/moderation/users/{author.id}"
    data = {"decision": "ban", "version": 1, "reason": "重复骚扰"}
    guest.call("PUT", path, data, 403)
    admin.call("PUT", f"/moderation/users/{admin.id}", data, 403)
    admin.call("PUT", path, data)
    author.call("POST", "/posts", {"title": "旧会话"}, 403)
    author.call("POST", f"/users/{guest.id}/friend-request", status=403)
    assert author.call("GET", "/me")["ban_reason"] == "重复骚扰"
    assert "账号已封禁" in author.call("GET", "/notifications")["items"][0]["detail"]
    admin.call("PUT", path, data, 409)
    admin.call("PUT", path, {"decision": "unban", "version": 2, "reason": "已复核"})
    author.call("POST", "/posts", {"title": "恢复发布"})
    assert any(
        x["action"] == "unban"
        for x in admin.call("GET", "/moderation/history")["items"]
    )
    with app.app_context():
        set_role(admin.id, False)
    admin.call("GET", "/moderation/users", status=403)


def callback(app, trace, result, *, valid=True, errcode=0):
    event_data = {
        "Event": "wxa_media_check", "trace_id": trace,
        "result": {"suggest": result},
    }
    if errcode is not None:
        event_data["errcode"] = errcode
    event = json.dumps(event_data).encode()
    key = b"0" * 32
    plain = (
        b"r" * 16
        + struct.pack(">I", len(event))
        + event
        + app.config["WECHAT_APP_ID"].encode()
    )
    encrypted = base64.b64encode(
        AES.new(key, AES.MODE_CBC, key[:16]).encrypt(pad(plain, 32))
    ).decode()
    signature = hashlib.sha1(
        "".join(sorted(["token", "1", "123", encrypted])).encode()
    ).hexdigest()
    return (
        app.test_client()
        .post(
            "/api/wechat/events",
            query_string={
                "msg_signature": signature if valid else "bad",
                "nonce": "123",
                "timestamp": "1",
            },
            json={"Encrypt": encrypted},
        )
        .status_code
    )


def test_wechat_versions_callback_and_review(app, actors, monkeypatch):
    author, guest, admin = actors
    grant(app, admin)
    monkeypatch.setitem(app.config, "LOCAL_MODERATION", "wechat")
    monkeypatch.setitem(app.config, "PUBLIC_API_ORIGIN", "https://local.test")
    monkeypatch.setitem(
        app.config,
        "WECHAT_PUSH_AES_KEY",
        base64.b64encode(b"0" * 32).decode().rstrip("="),
    )
    monkeypatch.setitem(app.config, "WECHAT_PUSH_TOKEN", "token")
    votes = []

    def image_check(openid, url):
        assert url.startswith("https://local.test/api/media/")
        key = uuid4().hex
        votes.append(key)
        return key

    monkeypatch.setattr(wx, "check_image", image_check)
    monkeypatch.setattr(wx, "check_text", lambda *_: "pass")
    pid = author.call(
        "POST",
        "/posts",
        {"title": "初版", "media_ids": [author.photo(), author.photo()]},
    )["id"]
    guest.call("GET", f"/posts/{pid}", status=404)
    guest.call("GET", f"/me/posts/{pid}", status=404)
    assert author.call("GET", f"/me/posts/{pid}")["moderation_state"] == "pending"
    with app.app_context():
        assert run_one()
        waiting = session().scalar(select(Submission).where(Submission.post_id == pid))
        assert now() + timedelta(minutes=29) < waiting.available_at <= now() + timedelta(minutes=30)
        assert not run_one()
    assert len(votes) == 2
    assert callback(app, votes[1], "pass", valid=False) == 403
    assert callback(app, votes[1], "pass", errcode=-1008) == 200
    assert callback(app, votes[1], "pass", errcode="0") == 200
    assert callback(app, votes[1], "pass", errcode=False) == 200
    assert callback(app, votes[1], "pass", errcode=None) == 200
    guest.call("GET", f"/posts/{pid}", status=404)
    assert callback(app, votes[1], "pass") == 200
    guest.call("GET", f"/posts/{pid}", status=404)
    # Expire the callback window. Only the missing image should get a fresh trace.
    for attempt in range(2, 11):
        with app.app_context():
            draft = session().scalar(select(Submission).where(Submission.post_id == pid))
            draft.available_at = now() - timedelta(seconds=1)
            session().commit()
            assert run_one()
            assert draft.attempts == attempt and draft.state == "waiting"
    assert len(votes) == 11
    assert author.call("GET", f"/me/posts/{pid}")["moderation_state"] == "waiting"
    guest.call("GET", f"/posts/{pid}", status=404)
    # Even a late retry can publish. Repeating the original result is idempotent.
    assert callback(app, votes[2], "pass") == 200
    published = guest.call("GET", f"/posts/{pid}")
    assert len(published["images"]) == 2
    for url in published["images"]:
        response = guest.client.get(url)
        assert response.status_code == 200 and response.mimetype == "image/jpeg"
        assert response.data.startswith(b"\xff\xd8")
    assert callback(app, votes[0], "pass") == 200
    assert guest.call("GET", f"/posts/{pid}")["title"] == "初版"
    author.call("PUT", f"/posts/{pid}", {"title": "待审修改"})
    monkeypatch.setattr(wx, "check_text", lambda *_: "review")
    with app.app_context():
        assert run_one()
    assert guest.call("GET", f"/posts/{pid}")["title"] == "初版"
    draft = next(
        p
        for p in admin.call("GET", "/moderation/posts?pending=1")["items"]
        if p["id"] == pid
    )
    assert draft["title"] == "待审修改" and draft["moderation_state"] == "review"
    admin.call(
        "PUT",
        f"/moderation/posts/{pid}",
        {
            "decision": "reject",
            "version": draft["decision_version"],
            "reason": "信息不完整",
        },
    )
    assert "信息不完整" in author.call("GET", "/notifications")["items"][0]["detail"]
    author.call(
        "PUT", f"/posts/{pid}", {"title": "完整", "media_ids": [author.photo()]}
    )
    monkeypatch.setattr(wx, "check_text", lambda *_: "pass")
    with app.app_context():
        assert run_one()
    row = author.call("GET", f"/me/posts/{pid}")
    admin.call(
        "PUT",
        f"/moderation/posts/{pid}",
        {"decision": "close", "version": row["decision_version"], "reason": "暂停公开"},
    )
    assert callback(app, votes[-1], "pass") == 200
    assert callback(app, votes[-1], "pass") == 200
    guest.call("GET", f"/posts/{pid}", status=404)

    timeout_id = author.call("POST", "/posts", {
        "title": "图片回调超时", "media_ids": [author.photo()]
    })["id"]
    with app.app_context():
        assert run_one()
        draft = session().scalar(select(Submission).where(Submission.post_id == timeout_id))
        for attempt in range(1, 11):
            assert draft.attempts == attempt and draft.state == "waiting"
            assert callback(app, votes[-1], "invalid") == 200
            draft.available_at = now() - timedelta(seconds=1)
            session().commit()
            assert run_one()
        assert draft.state == "review" and draft.attempts == 10
        assert "等待微信图片审核结果超时" in draft.reason
        assert not run_one()
    assert callback(app, votes[-1], "pass") == 200
    guest.call("GET", f"/posts/{timeout_id}", status=404)
    review = next(row for row in admin.call("GET", "/moderation/posts?pending=1")["items"]
                  if row["id"] == timeout_id)
    assert review["moderation_state"] == "review"
    admin.call("PUT", f"/moderation/posts/{timeout_id}", {
        "decision": "approve", "reason": "人工确认", "version": review["decision_version"]
    })
    assert guest.client.get(guest.call("GET", f"/posts/{timeout_id}")["images"][0]).status_code == 200
    assert author.call("GET", f"/me/posts/{pid}")["closed"]
    author.call("DELETE", f"/posts/{pid}")
    assert callback(app, votes[-1], "pass") == 200
    guest.call("GET", f"/posts/{pid}", status=404)


def test_provider_failure_to_human_review(app, actors, monkeypatch):
    author, guest, admin = actors
    grant(app, admin)
    monkeypatch.setitem(app.config, "LOCAL_MODERATION", "wechat")

    def unavailable(*args):
        raise wx.ProviderError("检测超时")

    monkeypatch.setattr(wx, "check_text", unavailable)
    pid = author.call("POST", "/posts", {"title": "重试"})["id"]
    with app.app_context():
        for attempt in range(1, 11):
            assert run_one()
            draft = session().scalar(
                select(Submission).where(Submission.post_id == pid)
            )
            assert draft.attempts == attempt
            assert draft.state == ("review" if attempt == 10 else "pending")
            draft.available_at = now() - timedelta(seconds=1)
            session().commit()
    item = author.call("GET", f"/me/posts/{pid}")
    assert item["moderation_state"] == "review"
    assert "文字送审失败" in item["reason"]
    guest.call("GET", f"/posts/{pid}", status=404)
    admin.call(
        "PUT",
        f"/moderation/posts/{pid}",
        {
            "decision": "approve",
            "reason": "人工通过",
            "version": item["decision_version"],
        },
    )
    assert guest.call("GET", f"/posts/{pid}")["title"] == "重试"
