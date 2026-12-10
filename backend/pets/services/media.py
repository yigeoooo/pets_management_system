import warnings
from io import BytesIO
from urllib.parse import urlsplit
from uuid import uuid4

from flask import current_app
from itsdangerous import BadSignature
from minio import Minio
from minio.error import MinioException, S3Error
from PIL import Image, ImageOps
from sqlalchemy import select
from urllib3 import PoolManager
from urllib3.exceptions import HTTPError

from ..models import Media, Post, Submission, SubmissionMedia
from ..support import ApiError, media_signer, uuid

Image.MAX_IMAGE_PIXELS = 24_000_000
MAX_IMAGE_BYTES = 8 * 1024 * 1024


def storage():
    config = current_app.config
    endpoint = config.get("MINIO_ENDPOINT", "")
    endpoint = endpoint if "://" in endpoint else f"http://{endpoint}"
    url = urlsplit(endpoint)
    if (
        not url.hostname
        or url.scheme not in ("http", "https")
        or url.path not in ("", "/")
    ):
        raise ApiError("图片存储地址未配置", 503)
    if not all(
        config.get(key)
        for key in ("MINIO_ACCESS_KEY", "MINIO_SECRET_KEY", "MINIO_BUCKET")
    ):
        raise ApiError("图片存储凭据未配置", 503)
    if "minio" not in current_app.extensions:
        current_app.extensions["minio"] = Minio(
            url.netloc,
            config["MINIO_ACCESS_KEY"],
            config["MINIO_SECRET_KEY"],
            secure=url.scheme == "https",
            http_client=PoolManager(timeout=8, retries=False),
        )
    return current_app.extensions["minio"], config["MINIO_BUCKET"]


def upload(repo, user, stream):
    repo.session.commit()  # Release the authentication connection during image processing.
    payload = stream.read(MAX_IMAGE_BYTES + 1)
    if len(payload) > MAX_IMAGE_BYTES:
        raise ApiError("上传图片不能超过 8 MB", 413)
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(
                BytesIO(payload), formats=("JPEG", "PNG", "WEBP", "GIF")
            ) as source:
                source.seek(0)
                image = ImageOps.exif_transpose(source)
                image.thumbnail((2048, 2048))
                transparent = "A" in image.getbands() or "transparency" in image.info
                mode, fmt = ("RGBA", "PNG") if transparent else ("RGB", "JPEG")
                output = BytesIO()
                clean_image = image.convert(mode)
                clean_image.info.clear()
                clean_image.save(output, format=fmt)
    except (
        OSError,
        ValueError,
        Image.DecompressionBombWarning,
        Image.DecompressionBombError,
    ):
        raise ApiError("请选择有效的 JPEG、PNG、WebP 或 GIF 图片") from None
    media_id = uuid4()
    content_type = f"image/{fmt.lower()}"
    size = output.tell()
    output.seek(0)
    client, bucket = storage()
    try:
        client.put_object(
            bucket, str(media_id), output, size, content_type=content_type
        )
    except (HTTPError, MinioException, ValueError):
        raise ApiError("图片存储暂时不可用", 503) from None
    repo.add(
        Media,
        id=media_id,
        uploader_id=user,
        content_type=content_type,
        byte_size=size,
    )
    return media_id


PREVIEW_WIDTHS = {"card": 640, "avatar": 128}


def stored_image(client, bucket, media_id, size):
    if not size:
        return client.get_object(bucket, str(media_id))
    key = f"previews/{size}/{media_id}.webp"
    try:
        return client.get_object(bucket, key)
    except S3Error as error:
        if error.code != "NoSuchKey":
            raise

    # Existing uploads acquire the same reusable preview on their first request.
    source = client.get_object(bucket, str(media_id))
    try:
        with Image.open(BytesIO(source.read())) as image:
            image.thumbnail((PREVIEW_WIDTHS[size], PREVIEW_WIDTHS[size]))
            output = BytesIO()
            image.save(output, "WEBP", quality=78, method=3)
    finally:
        source.close()
        source.release_conn()
    length = output.tell()
    output.seek(0)
    client.put_object(bucket, key, output, length, content_type="image/webp")
    output.seek(0)
    return output


def open_image(repo, signature, size=None):
    if size and size not in PREVIEW_WIDTHS:
        raise ApiError("未知图片尺寸")
    try:
        claims = media_signer().loads(signature, max_age=3600)
        if isinstance(claims, dict):
            media_id = uuid(claims["media"])
            if "scan" in claims:
                draft = repo.get(Submission, claims["scan"])
                if not draft or draft.state not in ("pending", "waiting"):
                    raise ApiError("图片链接已失效", 404)
                exists = repo.session.scalar(
                    select(SubmissionMedia.position).where(
                        SubmissionMedia.submission_id == draft.id,
                        SubmissionMedia.media_id == media_id,
                    )
                )
                if exists is None:
                    raise ApiError("图片不存在", 404)
            elif "post" in claims:
                post = repo.get(Post, claims["post"])
                from ..models import Listing, Profile

                listing = (
                    repo.get(Listing, post.id)
                    if post and post.kind == "adoption"
                    else None
                )
                if (
                    not post
                    or post.deleted_at
                    or post.closed
                    or post.author_hidden
                    or not repo.get(Profile, post.author_id).posts_public
                    or post.published_no != claims["version"]
                    or (listing and listing.status == "withdrawn")
                ):
                    raise ApiError("图片链接已失效", 404)
        else:
            media_id = uuid(claims)
    except BadSignature:
        raise ApiError("图片链接失效，请刷新", 404) from None
    media = repo.get(Media, media_id)
    if not media:
        raise ApiError("图片不存在", 404)
    client, bucket = storage()
    try:
        stream = stored_image(client, bucket, media_id, size)
    except S3Error as error:
        if error.code == "NoSuchKey":
            raise ApiError("图片不存在", 404) from None
        raise ApiError("图片存储暂时不可用", 503) from None
    except (HTTPError, MinioException, ValueError):
        raise ApiError("图片存储暂时不可用", 503) from None

    if isinstance(stream, BytesIO):
        payload = stream.getvalue()
        return [payload], "image/webp", len(payload), stream.close

    def close():
        stream.close()
        stream.release_conn()

    return stream.stream(64 * 1024), ("image/webp" if size else media.content_type), int(stream.headers["Content-Length"]), close
