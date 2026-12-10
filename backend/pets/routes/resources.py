from flask import Blueprint, Response, g, request

from ..database import session
from ..repositories.base import Repository
from ..services import media
from ..support import ApiError, authenticated, image_url

resources = Blueprint("resources", __name__)


@resources.post("/media")
@authenticated
def upload():
    file = request.files.get("file")
    if file is None:
        raise ApiError("请选择图片")
    key = media.upload(Repository(session()), g.user_id, file.stream)
    return {"id": key, "url": image_url(key)}, 201


@resources.get("/media/<signature>")
def image(signature):
    chunks, content_type, length, close = media.open_image(
        Repository(session()), signature, request.args.get("size")
    )
    response = Response(
        chunks,
        content_type=content_type,
        headers={
            "Content-Length": str(length),
            "Cache-Control": "private, max-age=600",
            "X-Content-Type-Options": "nosniff",
        },
    )
    response.call_on_close(close)
    return response
