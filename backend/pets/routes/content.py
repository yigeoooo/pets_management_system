from flask import Blueprint, current_app, g, request
import hashlib
import re
from urllib.parse import urlencode
from urllib.request import urlopen
import json
from datetime import datetime

from ..database import session
from ..repositories.messaging import MessageRepository
from ..repositories.content import ContentRepository
from ..services.content import ContentService, visible_post
from ..support import (
    ApiError, authenticated, body, cursor, integer, optional_authenticated, present,
)

content = Blueprint("content", __name__)


@content.get("/location/city")
def location_city():
    key = (current_app.config.get("TENCENT_MAP_KEY") or "").strip()
    if not key:
        raise ApiError("服务端尚未配置地图逆地址解析密钥", 503)
    try:
        latitude = float(request.args["latitude"])
        longitude = float(request.args["longitude"])
        if not (-90 <= latitude <= 90 and -180 <= longitude <= 180):
            raise ValueError
    except (KeyError, ValueError):
        raise ApiError("定位坐标无效")
    path = "/ws/geocoder/v1/"
    location = f"{latitude},{longitude}"
    params = {"key": key, "location": location}
    secret = (current_app.config.get("TENCENT_MAP_SK") or "").strip()
    if secret:
        # Tencent signs the raw parameters in name order, before URL encoding.
        raw = f"{path}?key={key}&location={location}{secret}"
        params["sig"] = hashlib.md5(raw.encode()).hexdigest()
    try:
        with urlopen(f"https://apis.map.qq.com{path}?{urlencode(params)}", timeout=4) as response:
            result = json.loads(response.read())
    except (OSError, ValueError) as error:
        current_app.logger.warning("Tencent geocoder response failed: %s", type(error).__name__)
        raise ApiError("地图服务暂时不可用，请稍后重试", 502)
    status = result.get("status") if isinstance(result, dict) else None
    if type(status) is not int:
        raise ApiError("地图服务响应异常", 502)
    if status != 0:
        current_app.logger.warning("Tencent geocoder status=%d signed=%s", status, bool(secret))
        if status == 111:
            raise ApiError("腾讯地图签名校验失败（111），请检查服务端地图 Key 和 SK", 502)
        if status == 121:
            raise ApiError("腾讯地图暂时无法解析当前位置（服务状态 121），请手动选择省份和城市", 503)
        raise ApiError(f"腾讯地图解析失败（{status}）", 502)
    place = result.get("result")
    component = place.get("address_component") if isinstance(place, dict) else None
    city = component.get("city") if isinstance(component, dict) else None
    if not isinstance(city, str) or not city.strip():
        raise ApiError("当前位置没有可识别的城市，请手动选择", 422)
    province = component.get("province") if isinstance(component, dict) else None
    province = province.strip() if isinstance(province, str) else ""
    city = city.strip()
    region = "/".join(part for part in (province, city) if part)
    return {"city": city, "province": province, "region": region}


def service():
    return ContentService(ContentRepository(session()), g.user_id)


def entries(rows):
    for row in present(rows):
        row["author_avatar_url"] = row.pop("avatar_url", None)
    return rows


def page(rows):
    return {"items": entries(rows), "next_cursor": rows[-1]["id"] if rows else None}


@content.get("/posts")
@optional_authenticated
def posts():
    mine = request.args.get("mine") == "1"
    if mine and not g.user_id:
        raise ApiError("请先登录", 401)
    kind = request.args.get("kind")
    if kind not in (None, "share", "adoption"):
        raise ApiError("内容类型无效")
    limit = min(integer(request.args.get("limit", 20)), 50)
    sort = request.args.get("sort")
    if mine or sort is None:
        return page(service().posts(kind=kind, mine=mine, before=cursor(), limit=limit))
    if sort not in ("random", "latest", "likes", "comments"):
        raise ApiError("排序方式无效")
    seed = request.args.get("seed", "")
    if sort == "random" and not re.fullmatch(r"[a-zA-Z0-9-]{1,48}", seed):
        raise ApiError("随机浏览参数无效")
    boundary = None
    after = request.args.get("after")
    if after:
        metric, separator, key = after.partition(":")
        pattern = r"[0-9a-f]{32}" if sort == "random" else r"[0-9]{1,19}"
        if not separator or not re.fullmatch(pattern, metric):
            raise ApiError("分页游标无效")
        boundary = (metric if sort == "random" else int(metric), integer(key))
    filters = dict(kind=kind, search=request.args.get("q", "").strip()[:80],
                   city=request.args.get("city", "").strip()[:80], sort=sort, seed=seed)
    feed = service()
    pins = [] if after else feed.posts(**filters, pinned_only=True, limit=None)
    rows = feed.posts(**filters, pinned_only=False, boundary=boundary, limit=limit + 1)
    result = page(pins + rows[:limit])
    result["next_cursor"] = None
    if len(rows) > limit:
        last = rows[limit - 1]
        metric = {"likes": last["like_count"], "comments": last["comment_count"],
                  "latest": last["id"]}.get(sort)
        if sort == "random":
            metric = hashlib.md5(f"{seed}{last['id']}".encode()).hexdigest()
        result["next_cursor"] = f"{metric}:{last['id']}"
    return result


@content.post("/posts")
@authenticated
def publish():
    return {"id": service().save_post(body(), "share")}, 201


@content.post("/adoptions")
@authenticated
def publish_listing():
    return {"id": service().save_post(body(), "adoption")}, 201


@content.put("/adoptions/<int:key>/status")
@authenticated
def change_status(key):
    return service().change_status(key, body())


@content.get("/posts/<int:key>")
@optional_authenticated
def detail(key):
    return detail_with_permissions(service().detail(key))


@content.get("/me/posts/<int:key>")
@authenticated
def own_submission(key):
    return detail_with_permissions(service().author_detail(key))


@content.put("/me/posts/<int:key>/visibility")
@authenticated
def post_visibility(key):
    service().set_post_visibility(key, body())
    return "", 204


def detail_with_permissions(row):
    from ..services.moderation import is_admin
    return dict(entries([row])[0], can_manage_pin=bool(g.user_id and is_admin(g.user_id)))


@content.put("/posts/<int:key>")
@authenticated
def edit(key):
    service().save_post(body(), key=key)
    return "", 204


@content.delete("/posts/<int:key>")
@authenticated
def remove(key):
    service().delete_post(key)
    return "", 204


@content.get("/posts/<int:key>/comments")
@optional_authenticated
def comments(key):
    return page(
        service().comments(
            key, cursor(), min(integer(request.args.get("limit", 40)), 100)
        )
    )


def ranked_comment_page(repo, key):
    sort = request.args.get("sort", "likes")
    if sort not in ("latest", "likes", "replies"):
        raise ApiError("评论排序方式无效")
    after = request.args.get("after")
    boundary = None
    if after is not None:
        if not re.fullmatch(r"[01]:[0-9]{1,19}:[0-9]{1,19}:[0-9]{1,19}", after):
            raise ApiError("评论分页参数无效")
        boundary = tuple(map(int, after.split(":")))
        if max(boundary) >= 2**63 or min(boundary[2:]) == 0:
            raise ApiError("评论分页参数无效")
    limit = min(integer(request.args.get("limit", 40)), 100)
    rows, next_cursor = repo.ranked_comments(key, g.user_id, sort, boundary, limit)
    return {"items": present(rows), "next_cursor": next_cursor}


@content.get("/posts/<int:key>/comment-threads")
@optional_authenticated
def ranked_comments(key):
    repo = ContentRepository(session())
    visible_post(repo, g.user_id, key, lock=False)
    return ranked_comment_page(repo, key)


@content.route("/posts/<int:key>/comments/<int:comment_id>/like", methods=["PUT", "DELETE"], defaults={"action": "like"})
@content.route("/posts/<int:key>/comments/<int:comment_id>/pin", methods=["PUT", "DELETE"], defaults={"action": "pin"})
@authenticated
def comment_action(key, comment_id, action):
    service().interact_with_comment(key, comment_id, action, request.method == "PUT")
    return "", 204


@content.post("/posts/<int:key>/comments")
@authenticated
def comment(key):
    return {"id": service().comment(key, body())}, 201


@content.put("/posts/<int:key>/comments/<int:comment_id>")
@authenticated
def edit_comment(key, comment_id):
    service().edit_comment(key, comment_id, body())
    return "", 204


@content.get("/me/comments")
@authenticated
def my_comments():
    return {"items": ContentRepository(session()).user_comments(g.user_id, cursor())}


@content.get("/me/history")
@authenticated
def my_history():
    return history_page(g.user_id, g.user_id)


def history_page(owner, viewer):
    value = request.args.get("before")
    boundary = None
    if value:
        try:
            timestamp, post_id = value.rsplit("|", 1)
            boundary = (datetime.fromisoformat(timestamp), integer(post_id))
            if boundary[0].tzinfo is None:
                raise ValueError
        except ValueError:
            raise ApiError("无效的浏览记录游标") from None
    items = ContentRepository(session()).views(owner, viewer, boundary, limit=31)
    next_cursor = None
    if len(items) > 30:
        items.pop()
        last = items[-1]
        next_cursor = f"{last['viewed_at'].isoformat()}|{last['id']}"
    return {"items": items, "next_cursor": next_cursor}


@content.delete("/posts/<int:key>/comments/<int:comment_id>")
@authenticated
def delete_comment(key, comment_id):
    service().remove_comment(key, comment_id)
    return "", 204


@content.route("/posts/<int:key>/like", methods=["PUT", "DELETE"])
@authenticated
def like(key):
    service().set_like(key, request.method == "PUT")
    return "", 204


@content.delete("/notifications/<int:key>")
@authenticated
def delete_notice(key):
    ContentRepository(session()).delete_notice(g.user_id, key)
    return "", 204


NOTICE_GROUPS = {
    "likes": ("like",), "friends": ("friend_request", "friend_accepted"),
    "comments": ("comment", "mention"),
    "system": ("moderation", "review_request", "report_request", "adoption_update", "adoption_request"),
}


@content.get("/notifications/unread")
@authenticated
def unread():
    counts = ContentRepository(session()).unread_notices(g.user_id)
    groups = {name: sum(counts.get(kind, 0) for kind in kinds)
              for name, kinds in NOTICE_GROUPS.items()}
    groups["chats"] = sum(r["unread_count"] for r in MessageRepository(session()).inbox(g.user_id))
    return groups


@content.get("/notifications")
@authenticated
def notices():
    group = request.args.get("group")
    if group is not None and group not in NOTICE_GROUPS:
        raise ApiError("消息分类无效")
    return {"items": present(service().notifications(cursor(), NOTICE_GROUPS.get(group)))}


@content.get("/pet-species")
@authenticated
def species():
    return {"items": service().species()}


@content.get("/pets")
@authenticated
def pets():
    return {"items": present(service().pets())}


@content.post("/pets")
@authenticated
def create_pet():
    return {"id": service().save_pet(body())}, 201


@content.put("/pets/<int:key>")
@authenticated
def edit_pet(key):
    service().save_pet(body(), key)
    return "", 204


@content.delete("/pets/<int:key>")
@authenticated
def archive(key):
    service().archive(key)
    return "", 204
