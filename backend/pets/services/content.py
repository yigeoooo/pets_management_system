from flask import current_app

from ..models import (
    Comment,
    CommentPhoto,
    Listing,
    Ownership,
    Pet,
    PetPhoto,
    Post,
    PostLike,
    SharePet,
    Species,
    User,
)
from ..repositories.base import Repository, fields
from ..repositories.content import ContentRepository
from ..support import ApiError, birthday, choice, integer, string
from .common import notify, now, photos
from .submissions import submit


def visible_post(repo: Repository, user: int, key: int, *, contact=False, lock=True):
    post = repo.get(Post, key, lock=lock)
    if not post or post.deleted_at or post.closed or not post.published_no:
        raise ApiError("帖子已撤下或删除", 404)
    listing = repo.get(Listing, key) if post.kind == "adoption" else None
    if listing and listing.status == "withdrawn" and post.author_id != user:
        raise ApiError("帖子已撤下或删除", 404)
    if contact and listing and listing.status != "open":
        raise ApiError("这条领养信息已关闭", 409)
    return post, listing


class ContentService:
    def __init__(self, repo: ContentRepository, user: int):
        self.repo = repo
        self.user = user

    def posts(self, **filters):
        return self.repo.posts(self.user, **filters)

    def detail(self, key):
        rows = self.posts(key=key)
        if not rows:
            raise ApiError("帖子已撤下或删除", 404)
        return rows[0]

    def author_detail(self, key):
        rows = self.posts(key=key, mine=True)
        if not rows:
            raise ApiError("帖子不存在", 404)
        return rows[0]

    def comments(self, key, before, limit):
        visible_post(self.repo, self.user, key, lock=False)
        return self.repo.comments(key, before, limit)

    def delete_post(self, key):
        self.hide(*self.published_by_me(key))

    def species(self):
        return self.repo.species()

    def pets(self):
        return self.repo.pets(self.user)

    def owned_pet(self, key):
        pet = self.repo.owned_pet(self.user, key)
        if not pet:
            raise ApiError("该宠物不存在或不属于你", 404)
        return pet

    def save_pet(self, data, key=None):
        pet = self.owned_pet(key) if key else None
        species = string(data, "species_code", 30, True)
        if not self.repo.get(Species, species):
            raise ApiError("请选择宠物种类")
        existing = (
            self.repo.photos(PetPhoto, PetPhoto.pet_id, [key]).get(key, [])
            if key
            else []
        )
        images = photos(self.repo, self.user, data, 6, existing)
        details = {
            "name": string(data, "name", 30, True),
            "species_code": species,
            "breed": string(data, "breed", 50),
            "sex": choice(data, "sex", ("male", "female", "unknown"), "unknown"),
            "birth_date": birthday(data.get("birth_date")),
            "description": string(data, "description", 1000),
        }
        if pet:
            for name, value in details.items():
                setattr(pet, name, value)
        else:
            pet = self.repo.add(Pet, **details)
            self.repo.add(Ownership, pet_id=pet.id, user_id=self.user)
        self.repo.replace_photos(PetPhoto, PetPhoto.pet_id, pet.id, images)
        return pet.id

    def archive(self, key):
        pet = self.owned_pet(key)
        if self.repo.active_listing(key):
            raise ApiError("请先结束该宠物的领养流程", 409)
        pet.archived_at = now()

    def published_by_me(self, key):
        post = self.repo.get(Post, key, lock=True)
        if not post or post.deleted_at:
            raise ApiError("帖子已删除", 404)
        listing = self.repo.get(Listing, key)
        if post.author_id != self.user:
            raise ApiError("只有发布者可以修改", 403)
        return post, listing

    def save_post(self, data, kind=None, key=None):
        if key:
            post, listing = self.published_by_me(key)
        title = string(data, "title", 80, True)
        content = string(data, "body", 3000)
        images = photos(self.repo, self.user, data, 9)
        if not key:
            pet_id = integer(data["pet_id"]) if data.get("pet_id") is not None else None
            if pet_id:
                self.owned_pet(pet_id)
            post = self.repo.add(
                Post,
                author_id=self.user,
                kind=kind,
                title="",
                body="",
                submission_no=0,
                published_no=0,
            )
            listing = None
            if kind == "adoption":
                if pet_id and self.repo.active_listing(pet_id):
                    raise ApiError("这只宠物已有待领养的帖子", 409)
                listing = self.repo.add(
                    Listing,
                    post_id=post.id,
                    pet_id=pet_id,
                    city=string(data, "city", 50, True),
                    requirements=string(data, "requirements", 2000),
                )
            elif pet_id:
                self.repo.add(SharePet, post_id=post.id, pet_id=pet_id)
        city = string(data, "city", 50, True) if listing else ""
        requirements = string(data, "requirements", 2000) if listing else ""
        local_demo = (
            current_app.config["APP_ENV"] == "local"
            and self.repo.get(User, self.user).openid.startswith("local:")
            and current_app.config.get("LOCAL_MODERATION", "demo") == "demo"
        )
        submit(self.repo, post, title, content, city, requirements, images, local_demo)
        return post.id

    @staticmethod
    def hide(post, listing):
        post.deleted_at = now()
        if listing and listing.status == "open":
            listing.status, listing.updated_at = "withdrawn", now()
            listing.version += 1

    def change_status(self, key, data):
        target = choice(data, "status", ("open", "adopted", "withdrawn"))
        version = integer(data.get("version"))
        post, listing = self.published_by_me(key)
        if post.closed or not post.published_no:
            raise ApiError("帖子尚未公开或已下架", 409)
        if not listing:
            raise ApiError("领养信息不存在", 404)
        if listing.status == target and version in (
            listing.version,
            listing.version - 1,
        ):
            return fields(listing, "status", "version")
        if version != listing.version:
            raise ApiError("帖子已更新，请刷新后操作", 409)
        if listing.status != "open" and target != "open":
            raise ApiError("请先重新开放帖子", 409)
        if target == "open" and listing.pet_id:
            self.owned_pet(listing.pet_id)
            if self.repo.active_listing(listing.pet_id):
                raise ApiError("这只宠物已有待领养的帖子", 409)
        listing.status, listing.updated_at = target, now()
        listing.version += 1
        return fields(listing, "status", "version")

    def comment(self, key, data):
        post, _ = visible_post(self.repo, self.user, key, contact=True)
        images = photos(self.repo, self.user, data, 4)
        content = string(data, "body", 1000)
        if not content and not images:
            raise ApiError("评论需包含文字或图片")
        parent_id = (
            integer(data["parent_id"]) if data.get("parent_id") is not None else None
        )
        recipients = {post.author_id}
        if parent_id:
            parent = self.repo.get(Comment, parent_id)
            if not parent or parent.post_id != key or parent.deleted_at:
                raise ApiError("回复的评论不存在", 404)
            recipients.add(parent.author_id)
        comment = self.repo.add(
            Comment, author_id=self.user, post_id=key, body=content, parent_id=parent_id
        )
        self.repo.replace_photos(
            CommentPhoto, CommentPhoto.comment_id, comment.id, images
        )
        for recipient in recipients:
            notify(self.repo, self.user, recipient, "comment", key)
        return comment.id

    def remove_comment(self, key, comment_id):
        visible_post(self.repo, self.user, key)
        item = self.repo.get(Comment, comment_id)
        if not item or item.author_id != self.user or item.post_id != key:
            raise ApiError("只能删除自己的评论", 403)
        item.deleted_at = item.deleted_at or now()

    def set_like(self, key, enabled):
        visible_post(self.repo, self.user, key)
        if enabled:
            self.repo.like(self.user, key)
        else:
            self.repo.remove(PostLike, (key, self.user))

    def notifications(self, before):
        rows = self.repo.notices(self.user, before)
        result = [
            fields(
                r,
                "id",
                "kind",
                "post_id",
                "actor_id",
                "created_at",
                "read_at",
                "detail",
            )
            for r in rows
        ]
        for row in rows:
            row.read_at = row.read_at or now()
        return result
