from flask import Blueprint, g, request

from ..database import session
from ..repositories.messaging import MessageRepository
from ..services.messaging import Messaging
from ..support import ApiError, authenticated, body, cursor, integer, present

messaging = Blueprint("messaging", __name__)


def service():
    return Messaging(MessageRepository(session()), g.user_id)


@messaging.get("/conversations")
@authenticated
def conversations():
    return {"items": present(service().inbox())}


@messaging.post("/users/<int:user_id>/messages")
@authenticated
def send(user_id):
    return service().send(user_id, body())


@messaging.post("/conversations/<int:key>/<action>")
@authenticated
def respond(key, action):
    if action not in ("accept", "decline"):
        raise ApiError("消息请求操作无效", 404)
    service().respond(key, action == "accept")
    return "", 204


@messaging.delete("/conversations/<int:key>/inbox")
@authenticated
def hide_conversation(key):
    service().hide(key)
    return "", 204


@messaging.get("/conversations/<int:key>/messages")
@authenticated
def history(key):
    after = request.args.get("after")
    rows, conversation = service().history(
        key, integer(after) if after else cursor(), bool(after)
    )
    return {
        "items": present(rows),
        "status": conversation.status,
        "initiator_id": conversation.initiator_id,
    }


@messaging.delete("/conversations/<int:key>/messages/<int:message_id>")
@authenticated
def hide_message(key, message_id):
    service().hide_message(key, message_id)
    return "", 204
