from flask import Blueprint, g, request

from ..database import session
from ..repositories.content import ContentRepository
from ..services.moderation import Moderation
from .content import ranked_comment_page
from ..support import authenticated, body, cursor, present

moderation = Blueprint("moderation", __name__)


def service():
    return Moderation(ContentRepository(session()), g.user_id)


@moderation.post("/reports")
@authenticated
def report():
    service().report(body())
    return "", 204


@moderation.get("/moderation")
@authenticated
def queue():
    return {"items": present(service().queue())}


@moderation.put("/moderation/<int:key>")
@authenticated
def review(key):
    service().review(key, body())
    return "", 204


@moderation.get("/moderation/posts")
@authenticated
def all_posts():
    return {
        "items": present(
            service().listings(cursor(), request.args.get("pending") == "1", request.args.get("q", "").strip()[:80])
        )
    }


@moderation.get("/moderation/posts/<int:key>")
@authenticated
def post_detail(key):
    return dict(present([service().detail(key)])[0], can_manage_pin=True)


@moderation.get("/moderation/posts/<int:key>/comments")
@authenticated
def post_comments(key):
    return {"items": present(service().comments(key, cursor()))}


@moderation.get("/moderation/posts/<int:key>/comment-threads")
@authenticated
def ranked_comments(key):
    review = service()
    review.detail(key)
    return ranked_comment_page(review.repo, key)


@moderation.put("/moderation/posts/<int:key>")
@authenticated
def post_action(key):
    service().post_action(key, body())
    return "", 204


@moderation.get("/moderation/pins")
@authenticated
def pins():
    return {"items": service().pins(request.args.get("kind"))}


@moderation.route("/moderation/posts/<int:key>/pin", methods=["PUT", "DELETE"])
@authenticated
def pin(key):
    service().pin(key, request.method == "PUT", request.get_json(silent=True) or {})
    return "", 204


@moderation.get("/moderation/users")
@authenticated
def users():
    return {"items": service().users(cursor(), request.args.get("q", "").strip())}


@moderation.get("/moderation/users/<int:key>")
@authenticated
def user_profile(key):
    return present([service().user_profile(key)])[0]


@moderation.get("/moderation/users/<int:key>/posts")
@authenticated
def user_posts(key):
    return {"items": present(service().user_posts(key, cursor()))}


@moderation.get("/moderation/users/<int:key>/comments")
@authenticated
def user_comments(key):
    return {"items": present(service().user_comments(key, cursor()))}


@moderation.put("/moderation/users/<int:key>")
@authenticated
def account_action(key):
    service().account_action(key, body())
    return "", 204


@moderation.get("/moderation/history")
@authenticated
def history():
    return {"items": service().history(cursor())}
