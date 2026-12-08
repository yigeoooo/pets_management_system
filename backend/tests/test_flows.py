from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
from uuid import uuid4

import psycopg

from pets import db_options
from pets.migrate import INSTALLER, migrate, render_sql


def test_initial_sql(app, actors):
    assert INSTALLER.read_text() == render_sql()
    actor = actors[0]
    with psycopg.connect(**db_options(app.config), autocommit=True) as conn:
        conn.execute(INSTALLER.read_text())
        missing = conn.execute("""SELECT c.relname,a.attname FROM pg_class c JOIN pg_attribute a ON a.attrelid=c.oid
            WHERE c.relnamespace='public'::regnamespace AND c.relkind='r' AND a.attnum>0 AND NOT a.attisdropped
              AND (obj_description(c.oid) IS NULL OR col_description(c.oid,a.attnum) IS NULL)""").fetchall()
        assert not missing, missing
    migrate(app.config)
    assert actor.call("GET", "/me")["user_id"] == actor.id


def test_auth_profile_and_media(app, actors, monkeypatch):
    a, b, _ = actors
    avatar = a.photo()
    data = {
        "nickname": "小满",
        "city": "上海",
        "bio": "猫咪的日记",
        "avatar_id": avatar,
        "accepts_strangers": False,
    }
    assert a.call("PUT", "/me", data)["nickname"] == "小满"
    assert a.call("GET", "/me")["avatar_id"] == avatar
    assert b.call("GET", f"/users/{a.id}")["bio"] == data["bio"]
    assert a.id in [p["user_id"] for p in b.call("GET", "/users?q=小满")["items"]]
    b.call("PUT", "/me", data, 400)
    b.call("POST", f"/users/{a.id}/messages", message(), 403)
    assert (
        a.client.post(
            "/api/media",
            headers=a.headers,
            data={"file": (BytesIO(b"invalid"), "bad.png")},
        ).status_code
        == 400
    )
    assert a.client.get("/api/media/invalid").status_code == 404
    monkeypatch.setitem(app.config, "APP_ENV", "dev")
    assert (
        a.client.post("/api/auth/login", json={"local_name": "bad"}).status_code == 403
    )
    monkeypatch.setitem(app.config, "WECHAT_APP_SECRET", "test")
    from pets.services import accounts

    monkeypatch.setattr(
        accounts,
        "urlopen",
        lambda *args, **kwargs: BytesIO(b'{"openid":"mock-wechat-test"}'),
    )
    assert a.client.post("/api/auth/login", json={"code": "sample"}).status_code == 200
    a.call("POST", "/auth/logout")
    a.call("GET", "/me", status=401)


def test_pets_and_post_lifecycle(actors):
    owner, guest, _ = actors
    photo = owner.photo()
    pet = {"name": "豆包", "species_code": "cat", "media_ids": [photo]}
    assert any(s["code"] == "cat" for s in owner.call("GET", "/pet-species")["items"])
    pet_id = owner.call("POST", "/pets", pet)["id"]
    owner.call("PUT", f"/pets/{pet_id}", {**pet, "breed": "田园猫"})
    assert owner.call("GET", "/pets")["items"][0]["breed"] == "田园猫"
    guest.call("PUT", f"/pets/{pet_id}", pet, 404)
    data = {
        "title": "豆包的午睡",
        "body": "晒太阳",
        "media_ids": [photo],
        "pet_id": pet_id,
    }
    guest.call("POST", "/posts", data, 400)
    owner.call("POST", "/posts", {**data, "title": " "}, 400)
    pid = owner.call("POST", "/posts", data)["id"]
    path = f"/posts/{pid}"
    post = guest.call("GET", path)
    assert post["title"] == data["title"] and post["pet"]["id"] == pet_id
    assert guest.client.get(post["images"][0]).status_code == 200
    assert owner.call("GET", "/posts?kind=share&mine=1")["items"][0]["id"] == pid
    guest.call("PUT", path, data, 403)
    owner.call("PUT", path, {**data, "title": "更新后的标题"})
    assert (
        guest.call("GET", "/posts?kind=share&limit=1")["items"][0]["title"]
        == "更新后的标题"
    )
    assert all(
        p["id"] < pid for p in guest.call("GET", f"/posts?before={pid}")["items"]
    )
    guest.call("PUT", path + "/like")
    guest.call("PUT", path + "/like")
    assert owner.call("GET", path)["like_count"] == 1
    guest.call("DELETE", path + "/like")
    guest.call("DELETE", path, status=403)
    owner.call("DELETE", path)
    guest.call("GET", path, status=404)
    owner.call("DELETE", f"/pets/{pet_id}")
    assert owner.call("GET", "/pets")["items"] == []


def test_comments_and_notifications(actors):
    a, b, c = actors
    key = a.call("POST", "/posts", {"title": "柚子"})["id"]
    path = f"/posts/{key}/comments"
    image = b.photo()
    cid = b.call("POST", path, {"body": "🐾", "media_ids": [image]})["id"]
    c.call("POST", path, {"parent_id": cid, "body": "很可爱"})
    items = b.call("GET", path)["items"]
    assert items[0]["parent_id"] == cid and items[1]["images"]
    assert b.call("GET", "/notifications")["items"][0]["post_id"] == key
    assert b.call("GET", "/notifications")["items"][0]["read_at"]
    c.call("DELETE", path + f"/{cid}", status=403)
    b.call("DELETE", path + f"/{cid}")
    removed = c.call("GET", path)["items"][1]
    assert removed["body"] == "评论已删除" and removed["images"] == []
    c.call("POST", path, {}, 400)
    c.call("POST", path, {"body": "回复", "parent_id": cid}, 404)


def message(**kwargs):
    return {"body": "你好", "client_id": str(uuid4()), **kwargs}


def test_listing_and_referenced_message(actors):
    a, b, _ = actors
    pet = a.call("POST", "/pets", {"name": "花花", "species_code": "dog"})["id"]
    data = {
        "title": "给花花找个家",
        "city": "杭州",
        "requirements": "有耐心",
        "pet_id": pet,
    }
    key = a.call("POST", "/adoptions", data)["id"]
    a.call("POST", "/adoptions", data, 409)
    a.call("DELETE", f"/pets/{pet}", status=409)
    path = f"/adoptions/{key}/status"
    b.call("PUT", path, {"status": "adopted", "version": 1}, 403)
    receipt = b.call("POST", f"/users/{a.id}/messages", message(post_id=key))
    history = f"/conversations/{receipt['conversation_id']}/messages"
    assert a.call("GET", history)["items"][0]["post_title"] == data["title"]
    b.call("POST", f"/posts/{key}/comments", {"body": "还在找家吗"})
    assert a.call("PUT", path, {"status": "adopted", "version": 1})["version"] == 2
    assert a.call("PUT", path, {"status": "adopted", "version": 1})["version"] == 2
    assert key not in [p["id"] for p in b.call("GET", "/posts?kind=adoption")["items"]]
    assert b.call("GET", f"/posts/{key}")["adoption_status"] == "adopted"
    a.call("PUT", path, {"status": "withdrawn", "version": 1}, 409)
    b.call("POST", f"/posts/{key}/comments", {"body": "旧页面"}, 409)
    a.call("PUT", path, {"status": "open", "version": 2})
    a.call("PUT", path, {"status": "withdrawn", "version": 3})
    assert a.call("GET", history)["items"][0]["post_id"] is None
    b.call("GET", f"/posts/{key}", status=404)
    b.call("GET", f"/posts/{key}/comments", status=404)
    assert a.call("GET", "/posts?mine=1&kind=adoption")["items"][0]["id"] == key
    a.call("DELETE", f"/posts/{key}")
    a.call("PUT", path, {"status": "open", "version": 4}, 404)
    assert a.call("GET", "/pets")["items"][0]["id"] == pet


def test_friendship_and_block(actors):
    a, b, _ = actors
    request_path = f"/users/{b.id}/friend-request"
    a.call("POST", request_path)
    assert b.call("GET", "/friend-requests")["items"][0]["requester_id"] == a.id
    b.call("PUT", f"/friend-requests/{a.id}", {"status": "declined"})
    a.call("POST", request_path)
    b.call("PUT", f"/friend-requests/{a.id}", {"status": "accepted"})
    assert a.call("GET", "/friendships")["items"][0]["user_id"] == b.id
    assert a.call("POST", f"/users/{b.id}/messages", message())["status"] == "accepted"
    a.call("DELETE", f"/friendships/{b.id}")
    assert b.call("POST", f"/users/{a.id}/messages", message())["status"] == "pending"
    a.call("POST", f"/users/{b.id}/block")
    assert a.call("GET", "/blocks")["items"][0]["user_id"] == b.id
    b.call("POST", f"/users/{a.id}/messages", message(), 403)
    b.call("POST", f"/users/{a.id}/friend-request", status=403)
    assert b.call("GET", "/conversations")["items"] == []
    a.call("DELETE", f"/users/{b.id}/block")
    a.call("POST", request_path)
    assert b.call("POST", f"/users/{a.id}/friend-request")["status"] == "accepted"


def test_dm_unread_retry_and_privacy(actors):
    a, b, c = actors
    greeting = message(media_ids=[a.photo()])
    route = f"/users/{b.id}/messages"
    receipt = a.call("POST", route, greeting)
    assert a.call("POST", route, greeting)["message_id"] == receipt["message_id"]
    base = f"/conversations/{receipt['conversation_id']}"
    a.call("POST", route, message(), 409)
    a.call("POST", base + "/accept", status=409)
    c.call("GET", base + "/messages", status=404)
    assert b.call("GET", "/conversations")["items"][0]["unread_count"] == 1
    assert b.call("GET", base + "/messages")["items"][0]["images"]
    assert b.call("GET", "/conversations")["items"][0]["unread_count"] == 0
    b.call("POST", base + "/accept")
    second = b.call("POST", f"/users/{a.id}/messages", message(body="收到！"))
    result = a.call("GET", base + "/messages?after=" + str(receipt["message_id"]))
    assert [m["id"] for m in result["items"]] == [second["message_id"]]
    assert (
        len(
            b.call("GET", base + "/messages?before=" + str(second["message_id"]))[
                "items"
            ]
        )
        == 1
    )
    assert b.call("GET", "/conversations")["items"][0]["last_message"] == "收到！"
    declined = c.call("POST", route, message())["conversation_id"]
    b.call("POST", f"/conversations/{declined}/decline")
    c.call("POST", route, message(), 403)


def test_reports(app, actors, monkeypatch):
    a, b, admin = actors
    monkeypatch.setitem(app.config, "MODERATOR_USER_IDS", str(admin.id))
    pid = a.call("POST", "/posts", {"title": "测试举报"})["id"]
    data = {"kind": "post", "target_id": pid, "reason": "不实信息"}
    b.call("POST", "/reports", data)
    b.call("POST", "/reports", data)
    b.call("GET", "/moderation", status=403)
    items = admin.call("GET", "/moderation")["items"]
    assert len(items) == 1 and items[0]["content"] == "测试举报"
    admin.call("PUT", "/moderation/" + str(items[0]["id"]), {"decision": "hide"})
    a.call("GET", f"/posts/{pid}", status=404)
    mid = a.call("POST", f"/users/{b.id}/messages", message())
    data.update(kind="message", target_id=mid["message_id"])
    admin.call("POST", "/reports", data, 404)
    b.call("POST", "/reports", data)
    report = admin.call("GET", "/moderation")["items"][0]
    admin.call("PUT", "/moderation/" + str(report["id"]), {"decision": "hide"})
    assert b.call("GET", "/conversations")["items"][0]["last_message"] == "消息已隐藏"
    assert (
        b.call("GET", f"/conversations/{mid['conversation_id']}/messages")["items"][0][
            "body"
        ]
        == "消息已隐藏"
    )


def test_racing_first_messages(actors, app):
    a, b, _ = actors

    def send(_):
        return (
            app.test_client()
            .post(f"/api/users/{b.id}/messages", headers=a.headers, json=message())
            .status_code
        )

    with ThreadPoolExecutor(2) as pool:
        assert sorted(pool.map(send, range(2))) == [201, 409]
    assert b.call("GET", "/conversations")["items"][0]["unread_count"] == 1


def test_concurrent_listing_updates_keep_one_decision(actors, app):
    owner = actors[0]
    key = owner.call("POST", "/adoptions", {"title": "糯米", "city": "杭州"})["id"]
    path = f"/api/adoptions/{key}/status"

    def change(status):
        with app.test_client() as client:
            return client.put(
                path, json={"status": status, "version": 1}, headers=owner.headers
            ).status_code

    with ThreadPoolExecutor(2) as workers:
        assert sorted(workers.map(change, ("adopted", "withdrawn"))) == [200, 409]
    post = owner.call("GET", f"/posts/{key}")
    assert post["version"] == 2
    assert post["adoption_status"] in ("adopted", "withdrawn")
