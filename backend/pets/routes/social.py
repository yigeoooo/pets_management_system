from flask import Blueprint, g, request

from ..database import session
from ..repositories.social import SocialRepository
from ..services.social import Relations
from ..support import authenticated, body, choice, present

social = Blueprint("social", __name__)


def service():
    return Relations(SocialRepository(session()), g.user_id)


@social.get("/friendships")
@authenticated
def friends():
    return {"items": present(service().contacts("accepted"))}


@social.get("/friend-requests")
@authenticated
def requests():
    return {"items": present(service().contacts("pending"))}


@social.post("/users/<int:user_id>/friend-request")
@authenticated
def send_request(user_id):
    return service().request(user_id)


@social.put("/friend-requests/<int:user_id>")
@authenticated
def decide(user_id):
    service().decide(user_id, choice(body(), "status", ("accepted", "declined")))
    return "", 204


@social.delete("/friendships/<int:user_id>")
@authenticated
def remove(user_id):
    service().remove(user_id)
    return "", 204


@social.route("/users/<int:user_id>/block", methods=["POST", "DELETE"])
@authenticated
def block(user_id):
    service().block(user_id, request.method == "POST")
    return "", 204


@social.get("/blocks")
@authenticated
def blocks():
    return {"items": service().blocks()}


@social.route("/users/<int:user_id>/follow", methods=["PUT", "DELETE"])
@authenticated
def follow(user_id):
    service().follow(user_id, request.method == "PUT")
    return "", 204
