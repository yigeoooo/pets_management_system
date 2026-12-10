from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
from uuid import uuid4

import psycopg

from pets import db_options
from pets.migrate import migrate


def test_initial_sql(app, actors):
    actor = actors[0]
    with psycopg.connect(**db_options(app.config), autocommit=True) as conn:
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


def test_cover_guest_browsing_and_snowflake_ids(actors):
    owner, guest, _ = actors
    cover = owner.photo()
    saved = owner.call(
        "PUT",
        "/me",
        {
            "nickname": "背景主人",
            "city": "",
            "bio": "",
            "avatar_id": None,
            "cover_id": cover,
            "accepts_strangers": True,
        },
    )
    assert saved["cover_id"] == cover and saved["cover_url"]
    pet_photo = owner.photo()
    owner.call(
        "POST",
        "/pets",
        {"name": "小橘", "species_code": "cat", "media_ids": [pet_photo]},
    )
    pid = owner.call("POST", "/posts", {"title": "欢迎", "body": "看猫咪"})["id"]
    assert pid > 2**40
    assert guest.client.get("/api/posts").status_code == 200
    post = guest.client.get("/api/posts/" + str(pid))
    assert post.status_code == 200
    assert guest.client.get(f"/api/posts/{pid}/comments").status_code == 200
    assert guest.client.get(f"/api/users/{owner.id}").status_code == 200
    assert guest.client.get("/api/posts?mine=1").status_code == 401
    assert guest.client.put(f"/api/posts/{pid}/like").status_code == 401
    assert guest.client.get(
        "/api/posts", headers={"Authorization": "Bearer expired"}
    ).status_code == 401
    assert owner.call("GET", "/pets")["items"][0]["images"]


def test_conversation_hide_is_private_and_new_messages_restore_it(actors):
    sender, receiver, outsider = actors
    receipt = sender.call(
        "POST", f"/users/{receiver.id}/messages", message(body="第一条")
    )
    receiver.call("POST", f"/conversations/{receipt['conversation_id']}/accept")
    key = receipt["conversation_id"]
    route = f"/conversations/{key}/inbox"
    outsider.call("DELETE", route, status=404)
    receiver.call("DELETE", route)
    assert receiver.call("GET", "/conversations")["items"] == []
    assert sender.call("GET", "/conversations")["items"]
    sender.call(
        "POST", f"/users/{receiver.id}/messages", message(body="新的消息")
    )
    assert receiver.call("GET", "/conversations")["items"][0]["last_message"] == "新的消息"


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
    owner.call("DELETE", f"/pets/{pet_id}", status=404)
    assert owner.call("GET", "/pets")["items"] == []


def test_comments_and_notifications(actors):
    a, b, c = actors
    key = a.call("POST", "/posts", {"title": "柚子"})["id"]
    path = f"/posts/{key}/comments"
    image = b.photo()
    cid = b.call("POST", path, {"body": "🐾", "media_ids": [image]})["id"]
    b.call("PUT", path + f"/{cid}", {"body": "修改后的评论"})
    assert b.call("GET", path)["items"][0]["body"] == "修改后的评论"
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


def test_profile_follows_and_received_interactions(actors):
    owner, peer, other = actors
    follow = f"/users/{owner.id}/follow"
    for _ in range(2):
        peer.call("PUT", follow)
    owner.call("POST", f"/users/{peer.id}/friend-request")
    peer.call("PUT", f"/friend-requests/{owner.id}", {"status": "accepted"})
    assert peer.call("GET", "/me")["follower_count"] == 1
    assert peer.call("GET", f"/users/{owner.id}")["following"]
    assert peer.call("GET", "/me")["following_count"] == 1
    assert owner.call("GET", "/me")["follower_count"] == 1
    owner.call("PUT", follow, status=400)
    peer.call("DELETE", follow)
    assert owner.call("GET", "/me")["follower_count"] == 0
    peer.call("PUT", follow)
    owner.call("PUT", f"/users/{peer.id}/follow")
    owner.call("POST", f"/users/{peer.id}/block")
    assert peer.call("GET", "/me")["follower_count"] == 0
    assert owner.call("GET", "/me")["follower_count"] == 0
    peer.call("PUT", follow, status=403)
    owner.call("DELETE", f"/users/{peer.id}/block")

    post = owner.call("POST", "/posts", {"title": "互动"})["id"]
    comments = f"/posts/{post}/comments"
    parent = owner.call("POST", comments, {"body": "我的评论"})["id"]
    peer.call("POST", comments, {"body": "回复", "parent_id": parent})
    other_post = other.call("POST", "/posts", {"title": "另一条帖子"})["id"]
    elsewhere = f"/posts/{other_post}/comments"
    parent2 = owner.call("POST", elsewhere, {"body": "留言"})["id"]
    reply = peer.call("POST", elsewhere, {"body": "收到", "parent_id": parent2})["id"]
    peer.call("PUT", f"{elsewhere}/{parent2}/like")
    peer.call("PUT", f"/posts/{post}/like")
    owner.call("PUT", f"/posts/{post}/like")
    profile = owner.call("GET", "/me")
    assert (profile["received_comments"], profile["received_likes"]) == (2, 2)
    peer.call("DELETE", f"{elsewhere}/{reply}")
    peer.call("DELETE", f"/posts/{post}/like")
    public = other.client.get(f"/api/users/{owner.id}").json
    assert (public["received_comments"], public["received_likes"]) == (1, 1)


def test_post_body_round_trips_for_share_and_adoption(actors):
    author, viewer, _ = actors
    body = "  首行缩进\r\n\r\n　第二段  保留空格\n" + "长段落" * 100 + "\n  "
    for endpoint in ("/posts", "/adoptions"):
        data = {"title": "格式", "body": body, "city": "杭州"}
        key = author.call("POST", endpoint, data)["id"]
        assert viewer.call("GET", f"/posts/{key}")["body"] == body.replace("\r\n", "\n")
        edited = "\n    重新编辑\n\n末行  "
        author.call("PUT", f"/posts/{key}", {**data, "body": edited})
        assert author.call("GET", f"/me/posts/{key}")["body"] == edited
        assert viewer.call("GET", f"/posts/{key}")["body"] == edited


def test_subscribed_interactions(app, actors, monkeypatch):
    import json
    from pets.services import subscriptions as sub

    owner, peer, _ = actors
    templates = {k: {"id": k, "actor": "thing1", "content": "thing2"}
                 for k in ("comment", "like", "message")}
    monkeypatch.setitem(app.config, "WECHAT_SUBSCRIBE_TEMPLATES", json.dumps(templates))
    owner.call("POST", "/me/subscriptions", {"templates": ["unknown"]}, 400)
    owner.call("POST", "/me/subscriptions", {"templates": list(templates)})
    key = owner.call("POST", "/posts", {"title": "柚子"})["id"]
    for _ in range(2):
        peer.call("PUT", f"/posts/{key}/like")
    peer.call("POST", f"/posts/{key}/comments", {"body": "可爱"})
    data = message()
    for _ in range(2):
        receipt = peer.call("POST", f"/users/{owner.id}/messages", data)
    sent = []
    monkeypatch.setattr(sub.wx, "access_token", lambda: "test")
    monkeypatch.setattr(sub.wx, "invoke", lambda path, payload, token: sent.append(payload))
    with app.app_context():
        for _ in templates:
            assert sub.deliver_one()
        assert not sub.deliver_one()
    by_kind = {item["template_id"]: item for item in sent}
    assert set(by_kind) == set(templates)
    assert all(item["touser"] == "local:" + owner.name for item in sent)
    assert by_kind["message"]["page"] == f"pages/chat/index?id={receipt['conversation_id']}&peer={peer.id}"
    assert by_kind["comment"]["data"]["thing2"]["value"] == "可爱"
    assert by_kind["like"]["data"]["thing1"]["value"] == peer.name
    assert len([n for n in owner.call("GET", "/notifications")["items"] if n["kind"] == "like"]) == 1
    peer.call("POST", f"/posts/{key}/comments", {"body": "再看一眼"})
    with app.app_context():
        assert not sub.deliver_one()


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
    evidence_id = b.photo()
    b.call("POST", "/reports", {
        "kind": "user", "target_id": a.id, "reason_codes": ["骚扰或辱骂"],
        "reason": "反复发送辱骂内容", "media_ids": [evidence_id],
    })
    user_report = admin.call("GET", "/moderation")["items"][0]
    assert user_report["target_user_id"] == a.id
    assert user_report["reason_codes"] == ["骚扰或辱骂"]
    assert len(user_report["evidence_images"]) == 1
    assert admin.call("GET", "/notifications?group=system")["items"][0]["kind"] == "report_request"
    admin.call("PUT", "/moderation/" + str(user_report["id"]), {"decision": "hide"})
    assert a.call("GET", "/me")["ban_reason"]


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


def test_delete_individual_messages_and_notices(actors):
    sender, recipient, other = actors
    post = sender.call("POST", "/posts", {"title": "照片"})["id"]
    recipient.call("PUT", f"/posts/{post}/like")
    notice = sender.call("GET", "/notifications")["items"][0]["id"]
    other.call("DELETE", f"/notifications/{notice}")
    assert sender.call("GET", "/notifications")["items"][0]["id"] == notice
    sender.call("DELETE", f"/notifications/{notice}")
    assert not sender.call("GET", "/notifications")["items"]
    receipt = sender.call("POST", f"/users/{recipient.id}/messages", message(body="第一条"))
    base = f"/conversations/{receipt['conversation_id']}"
    recipient.call("POST", base + "/accept")
    second = sender.call("POST", f"/users/{recipient.id}/messages", message(body="第二条"))
    path = base + "/messages/" + str(second["message_id"])
    other.call("DELETE", path, status=404)
    recipient.call("DELETE", path)
    recipient.call("DELETE", path)
    row = recipient.call("GET", "/conversations")["items"][0]
    assert row["unread_count"] == 1 and row["last_message"] == "第一条"
    assert [m["id"] for m in recipient.call("GET", base + "/messages")["items"]] == [receipt["message_id"]]
    assert len(sender.call("GET", base + "/messages")["items"]) == 2
    assert recipient.call("GET", base + f"/messages?after={receipt['message_id']}")["items"] == []


def test_reverse_geocoder_returns_full_city_region(app, monkeypatch):
    import json
    from hashlib import md5
    from io import BytesIO
    from urllib.parse import parse_qs, urlsplit

    from pets.routes import content as route

    class Response(BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *_):
            self.close()

    monkeypatch.setitem(app.config, "TENCENT_MAP_KEY", "test-key")
    monkeypatch.setitem(app.config, "TENCENT_MAP_SK", "test-secret")
    def geocode(url, timeout):
        query = parse_qs(urlsplit(url).query)
        raw = "/ws/geocoder/v1/?key=test-key&location=30.67,104.06test-secret"
        assert query["sig"] == [md5(raw.encode()).hexdigest()]
        return Response(json.dumps({
            "status": 0,
            "result": {"address_component": {"province": "四川省", "city": "成都市"}},
        }).encode())

    monkeypatch.setattr(route, "urlopen", geocode)

    response = app.test_client().get("/api/location/city?latitude=30.67&longitude=104.06")
    assert response.status_code == 200
    assert response.json == {"city": "成都市", "province": "四川省", "region": "四川省/成都市"}

    monkeypatch.setattr(route, "urlopen", lambda *_args, **_kwargs: Response(
        json.dumps({"status": 121, "message": "Daily quota exceeded"}).encode()
    ))
    limited = app.test_client().get("/api/location/city?latitude=30.67&longitude=104.06")
    assert limited.status_code == 503
    assert "服务状态 121" in limited.json["error"]
    assert "手动选择省份和城市" in limited.json["error"]


def test_comment_ranking_and_pinned_replies(actors):
    owner, peer, other = actors
    post = owner.call("POST", "/posts", {"title": "讨论"})["id"]
    path = f"/posts/{post}/comments"
    ranking = f"/posts/{post}/comment-threads"

    def comment(parent=None):
        return peer.call("POST", path, {"body": "猫", "parent_id": parent})["id"]

    liked, busy, newest = comment(), comment(), comment()
    reply = comment(busy)
    nested = comment(reply)
    for actor in (peer, peer, other):
        actor.call("PUT", f"{path}/{liked}/like")

    def ranked(sort=None):
        suffix = "?limit=2" + ("&sort=" + sort if sort else "")
        result, after = [], ""
        while True:
            page = peer.call("GET", ranking + suffix + after)
            result.extend(page["items"])
            if not page["next_cursor"]:
                return result
            after = "&after=" + page["next_cursor"]

    items = ranked()
    assert items[0]["id"] == liked and items[0]["like_count"] == 2 and items[0]["liked"]
    assert len({r["id"] for r in items}) == len(items) == 5
    assert ranked("latest")[0]["id"] == newest
    assert ranked("replies")[0]["id"] == busy
    peer.call("PUT", f"{path}/{nested}/pin", status=403)
    owner.call("PUT", f"{path}/{busy}/pin")
    owner.call("PUT", f"{path}/{nested}/pin")
    for sort in ("latest", "replies", "likes"):
        rows = ranked(sort)
        assert [c["id"] for c in rows if c["pinned"]] == [nested]
        assert rows[0]["id"] == rows[0]["thread_id"] == nested
        assert rows[0]["reply_to_name"] and len({c["id"] for c in rows}) == 5
    owner.call("DELETE", f"{path}/{nested}/pin")
    assert ranked()[0]["id"] == liked
    owner.call("PUT", f"{path}/{nested}/pin")
    peer.call("DELETE", f"{path}/{nested}")
    assert not any(c["pinned"] for c in ranked())
    peer.call("DELETE", f"{path}/{liked}/like")
    assert ranked()[0]["like_count"] == 1


def test_board_pins_and_moderator_search(app, actors, monkeypatch):
    admin, owner, viewer = actors
    monkeypatch.setitem(app.config, "MODERATOR_USER_IDS", str(admin.id))
    title = "板块测试"
    posts = [owner.call("POST", "/posts", {"title": title + str(i)})["id"] for i in range(5)]
    listing = owner.call("POST", "/adoptions", {"title": title, "city": "杭州"})["id"]
    path = lambda key: f"/moderation/posts/{key}/pin"
    viewer.call("PUT", path(posts[0]), status=403)
    assert admin.call("GET", f"/posts/{posts[0]}")["can_manage_pin"]
    for key in [listing, *posts[:2]]:
        admin.call("PUT", path(key))
    admin.call("PUT", path(posts[1]), {"order": 1})
    assert [r["id"] for r in admin.call("GET", "/moderation/pins?kind=share")["items"]] == posts[:2][::-1]
    assert admin.call("GET", "/moderation/pins?kind=adoption")["items"][0]["pin_order"] == 1
    for sort in ("latest", "likes", "comments", "random"):
        url = f"/posts?kind=share&q={title}&sort={sort}&limit=1&seed=test"
        first = viewer.call("GET", url)
        ids = [r["id"] for r in first["items"]]
        assert ids[:2] == posts[:2][::-1]
        after = first["next_cursor"]
        while after:
            page = viewer.call("GET", url + "&after=" + after)
            assert all(not r["pin_order"] for r in page["items"])
            ids.extend(r["id"] for r in page["items"])
            after = page["next_cursor"]
        assert sorted(ids) == sorted(posts)
    assert admin.call("GET", f"/moderation/posts?q={posts[0]}")["items"][0]["id"] == posts[0]
    assert not admin.call("GET", "/moderation/posts?q=无关标题xyz")["items"]
    admin.call("DELETE", path(posts[0]))
    owner.call("DELETE", f"/posts/{posts[1]}")
    assert not admin.call("GET", "/moderation/pins?kind=share")["items"]


def test_profile_city_is_included_with_comment_author(actors):
    author, commenter, _ = actors
    commenter.call("PUT", "/me", {
        "nickname": "成都猫友", "city": "四川省成都市", "accepts_strangers": True,
    })
    key = author.call("POST", "/posts", {"title": "成都猫猫"})["id"]
    commenter.call("POST", f"/posts/{key}/comments", {"body": "你好"})
    item = author.call("GET", f"/posts/{key}/comments")["items"][0]
    assert item["author_name"] == "成都猫友"
    assert item["author_city"] == "四川省成都市"


def test_profile_visibility_history_and_single_post_hide(actors):
    owner, visitor, _ = actors
    post_id = owner.call("POST", "/posts", {"title": "可见性测试"})["id"]
    visitor.call("GET", f"/posts/{post_id}")
    history = visitor.call("GET", "/me/history")["items"]
    assert history[0]["id"] == post_id and not history[0]["unavailable"]
    assert owner.call("GET", f"/users/{visitor.id}/history")["items"] == []
    owner.call("PUT", "/me/visibility", {
        "posts_public": False, "pets_public": False, "history_public": True,
    })
    assert owner.call("GET", f"/users/{owner.id}/posts")["items"] == []
    assert owner.call("GET", f"/users/{owner.id}/history")["items"] == []
    visitor.call("GET", f"/posts/{post_id}", status=404)
    owner.call("PUT", "/me/visibility", {
        "posts_public": True, "pets_public": True, "history_public": True,
    })
    assert owner.call("GET", f"/users/{owner.id}/posts")["items"][0]["id"] == post_id
    visitor.call("PUT", f"/me/posts/{post_id}/visibility", {"hidden": True}, 404)
    owner.call("PUT", f"/me/posts/{post_id}/visibility", {"hidden": True})
    assert owner.call("GET", "/posts?mine=1")["items"][0]["author_hidden"]
    assert visitor.call("GET", f"/users/{owner.id}/posts")["items"] == []
    visitor.call("GET", f"/posts/{post_id}", status=404)
    assert post_id not in [post["id"] for post in visitor.call("GET", "/posts?kind=share&sort=latest")["items"]]
    assert visitor.call("GET", "/me/history")["items"][0]["unavailable"]
    owner.call("PUT", f"/me/posts/{post_id}/visibility", {"hidden": False})
    assert visitor.call("GET", f"/posts/{post_id}")["id"] == post_id


def test_hidden_post_cannot_be_forwarded(actors):
    owner, friend, _ = actors
    post_id = owner.call("POST", "/posts", {"title": "只对自己可见"})["id"]
    owner.call("POST", f"/users/{friend.id}/friend-request")
    friend.call("PUT", f"/friend-requests/{owner.id}", {"status": "accepted"})
    route = f"/users/{friend.id}/messages"
    owner.call("POST", route, message(post_id=post_id, forward=True))
    owner.call("PUT", f"/me/posts/{post_id}/visibility", {"hidden": True})
    owner.call("POST", route, message(post_id=post_id, forward=True), 403)
    owner.call("PUT", "/me/visibility", {
        "posts_public": False, "pets_public": True, "history_public": False,
    })
    owner.call("PUT", f"/me/posts/{post_id}/visibility", {"hidden": False})
    owner.call("POST", route, message(post_id=post_id, forward=True), 403)


def test_feed_ranking_local_search_and_category_badges(actors):
    owner, guest, peer = actors
    def publish(city, title):
        return owner.call("POST", "/posts", {"title": title, "location_city": city})["id"]

    first = publish("杭州市", "布偶同城排行")
    second = publish("杭州市", "布偶同城排行")
    third = publish("杭州市", "布偶同城排行")
    publish("上海市", "布偶同城排行")
    publish("杭州市", "另一条主题")
    guest.call("PUT", f"/posts/{first}/like")
    peer.call("PUT", f"/posts/{first}/like")
    guest.call("POST", f"/posts/{second}/comments", {"body": "看看小猫"})
    base = "/posts?kind=share&q=同城排行&city=杭州&limit=1"
    def pages(sort):
        url = base + "&sort=" + sort + "&seed=one"
        result, after = [], ""
        for _ in range(4):
            page = guest.call("GET", url + after)
            result.extend(item["id"] for item in page["items"])
            if not page["next_cursor"]:
                return result
            after = "&after=" + page["next_cursor"]
        raise AssertionError("分页没有结束")

    assert pages("likes") == [first, third, second]
    assert pages("comments") == [second, third, first]
    assert pages("latest") == [third, second, first]
    assert set(pages("random")) == {first, second, third}
    assert pages("random") == pages("random")
    receipt = owner.call("POST", f"/users/{guest.id}/messages", message())
    assert guest.call("GET", "/notifications/unread")["chats"] == 1
    guest.call("GET", f"/conversations/{receipt['conversation_id']}/messages")
    assert guest.call("GET", "/notifications/unread")["chats"] == 0
    badges = owner.call("GET", "/notifications/unread")
    assert (badges["likes"], badges["comments"]) == (2, 1)
    assert owner.call("GET", "/notifications?group=comments")["items"][0]["excerpt"] == "看看小猫"
    badges = owner.call("GET", "/notifications/unread")
    assert (badges["likes"], badges["comments"]) == (2, 0)
    listing = owner.call("POST", "/adoptions", {"city": "杭州", "title": "领养排行"})["id"]
    assert guest.call("GET", "/posts?kind=adoption&city=杭州市&q=领养排行&sort=likes")["items"][0]["id"] == listing
