from flask import Blueprint, g, request

from ..database import session
from ..repositories.content import ContentRepository
from ..services.moderation import Moderation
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
            service().listings(cursor(), request.args.get("pending") == "1")
        )
    }


@moderation.put("/moderation/posts/<int:key>")
@authenticated
def post_action(key):
    service().post_action(key, body())
    return "", 204


@moderation.get("/moderation/users")
@authenticated
def users():
    return {"items": service().users(cursor())}


@moderation.put("/moderation/users/<int:key>")
@authenticated
def account_action(key):
    service().account_action(key, body())
    return "", 204


@moderation.get("/moderation/history")
@authenticated
def history():
    return {"items": service().history(cursor())}
