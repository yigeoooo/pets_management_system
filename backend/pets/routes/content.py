from flask import Blueprint, g, request

from ..database import session
from ..repositories.content import ContentRepository
from ..services.content import ContentService
from ..support import ApiError, authenticated, body, cursor, integer, present

content = Blueprint("content", __name__)


def service():
    return ContentService(ContentRepository(session()), g.user_id)


def entries(rows):
    for row in present(rows):
        row["author_avatar_url"] = row.pop("avatar_url", None)
    return rows


def page(rows):
    return {"items": entries(rows), "next_cursor": rows[-1]["id"] if rows else None}


@content.get("/posts")
@authenticated
def posts():
    kind = request.args.get("kind")
    if kind not in (None, "share", "adoption"):
        raise ApiError("内容类型无效")
    return page(
        service().posts(
            kind=kind,
            mine=request.args.get("mine") == "1",
            before=cursor(),
            limit=min(integer(request.args.get("limit", 20)), 50),
        )
    )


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
@authenticated
def detail(key):
    return entries([service().detail(key)])[0]


@content.get("/me/posts/<int:key>")
@authenticated
def own_submission(key):
    return entries([service().author_detail(key)])[0]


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
@authenticated
def comments(key):
    return page(
        service().comments(
            key, cursor(), min(integer(request.args.get("limit", 40)), 100)
        )
    )


@content.post("/posts/<int:key>/comments")
@authenticated
def comment(key):
    return {"id": service().comment(key, body())}, 201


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


@content.get("/notifications")
@authenticated
def notices():
    return {"items": service().notifications(cursor())}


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
