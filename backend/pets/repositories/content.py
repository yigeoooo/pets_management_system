from sqlalchemy import exists, func, or_, select
from sqlalchemy.dialects.postgresql import insert

from ..models import (
    Comment,
    CommentPhoto,
    Listing,
    Message,
    Notice,
    Ownership,
    Pet,
    PetPhoto,
    Post,
    PostLike,
    PostPhoto,
    Profile,
    Report,
    SharePet,
    Species,
    Submission,
)
from .base import Repository, fields


class ContentRepository(Repository):
    def species(self):
        return [
            dict(row)
            for row in self.session.execute(
                select(Species.code, Species.label).order_by(Species.label)
            ).mappings()
        ]

    def owned_pet(self, user, key):
        return self.session.scalar(
            select(Pet)
            .join(Ownership, Ownership.pet_id == Pet.id)
            .where(
                Pet.id == key,
                Pet.archived_at.is_(None),
                Ownership.ended_at.is_(None),
                Ownership.user_id == user,
            )
            .with_for_update()
        )

    def pets(self, user):
        query = (
            select(Pet, Species.label)
            .join(Species)
            .join(Ownership, Ownership.pet_id == Pet.id)
            .where(
                Ownership.user_id == user,
                Ownership.ended_at.is_(None),
                Pet.archived_at.is_(None),
            )
            .order_by(Pet.id.desc())
        )
        rows = self.session.execute(query).all()
        photos = self.photos(PetPhoto, PetPhoto.pet_id, [p.id for p, _ in rows])
        return [
            dict(
                fields(
                    p,
                    "id",
                    "name",
                    "species_code",
                    "breed",
                    "sex",
                    "birth_date",
                    "description",
                    "archived_at",
                ),
                species=label,
                media_ids=photos.get(p.id, []),
            )
            for p, label in rows
        ]

    def active_listing(self, key):
        return self.session.scalar(
            select(Listing.post_id).where(
                Listing.pet_id == key, Listing.status == "open"
            )
        )

    def posts(
        self,
        user,
        *,
        key=None,
        kind=None,
        mine=False,
        before=None,
        limit=20,
        admin=False,
        pending=False,
    ):
        likes = (
            select(func.count()).where(PostLike.post_id == Post.id).scalar_subquery()
        )
        comments = (
            select(func.count())
            .where(Comment.post_id == Post.id, Comment.deleted_at.is_(None))
            .scalar_subquery()
        )
        liked = exists().where(PostLike.post_id == Post.id, PostLike.user_id == user)
        query = (
            select(
                Post,
                Profile.nickname,
                Profile.avatar_id,
                Listing,
                Pet,
                Species.label,
                likes,
                comments,
                liked,
                Submission,
            )
            .join(Profile, Profile.user_id == Post.author_id)
            .outerjoin(Listing, Listing.post_id == Post.id)
            .outerjoin(SharePet, SharePet.post_id == Post.id)
            .outerjoin(Pet, Pet.id == func.coalesce(Listing.pet_id, SharePet.pet_id))
            .outerjoin(Species, Species.code == Pet.species_code)
            .join(
                Submission,
                (Submission.post_id == Post.id)
                & (Submission.version == Post.submission_no),
            )
        )
        if not admin:
            query = query.where(Post.deleted_at.is_(None))
            if not mine:
                query = query.where(Post.closed.is_(False), Post.published_no > 0)
        if pending:
            query = query.where(
                Submission.state.in_(("pending", "waiting", "review")),
                Post.deleted_at.is_(None),
            )
        if mine:
            query = query.where(Post.author_id == user)
        if key is not None and (admin or mine):
            query = query.where(Post.id == key)
        elif key is not None:
            query = query.where(
                Post.id == key,
                or_(
                    Listing.status.is_(None),
                    Listing.status != "withdrawn",
                    Post.author_id == user,
                ),
            )
        elif mine:
            query = query.where(Post.author_id == user)
        elif not admin:
            query = query.where(or_(Listing.status.is_(None), Listing.status == "open"))
        if before:
            query = query.where(Post.id < before)
        if kind:
            query = query.where(Post.kind == kind)
        rows = self.session.execute(query.order_by(Post.id.desc()).limit(limit)).all()
        photos = self.photos(PostPhoto, PostPhoto.post_id, [row[0].id for row in rows])
        from ..models import SubmissionMedia

        draft_photos = (
            self.photos(
                SubmissionMedia,
                SubmissionMedia.submission_id,
                [row[-1].id for row in rows],
            )
            if mine or admin
            else {}
        )
        items = []
        for (
            post,
            name,
            avatar,
            listing,
            pet,
            species,
            nlikes,
            ncomments,
            has_liked,
            draft,
        ) in rows:
            item = fields(
                post, "id", "author_id", "kind", "title", "body", "created_at"
            )
            item.update(
                author_name=name,
                avatar_id=avatar,
                like_count=nlikes,
                comment_count=ncomments,
                liked=has_liked,
                media_ids=photos.get(post.id, []),
                adoption_status=None,
                adoption_city=None,
                adoption_requirements=None,
                status_updated_at=None,
                version=None,
            )
            if listing:
                item.update(
                    adoption_status=listing.status,
                    adoption_city=listing.city,
                    adoption_requirements=listing.requirements,
                    status_updated_at=listing.updated_at,
                    version=listing.version,
                )
            if not mine and not admin:
                item.update(image_post=post.id, image_version=post.published_no)
            if admin and post.published_no and draft.version != post.published_no:
                item.update(
                    public_title=post.title,
                    public_body=post.body,
                    public_media_ids=photos.get(post.id, []),
                    public_city=item["adoption_city"],
                    public_requirements=item["adoption_requirements"],
                )
            if mine or admin:
                item.update(
                    title=draft.title,
                    body=draft.body,
                    closed=post.closed,
                    deleted=bool(post.deleted_at),
                    decision_version=post.decision_version,
                    moderation_state=draft.state,
                    reason=draft.reason,
                    published_no=post.published_no,
                    submission_no=draft.version,
                    adoption_city=draft.city,
                    adoption_requirements=draft.requirements,
                    media_ids=draft_photos.get(draft.id, []),
                )
            if pet:
                item["pet"] = {"id": pet.id, "name": pet.name, "species": species}
            items.append(item)
        return items

    def comments(self, key, before, limit):
        stmt = (
            select(Comment, Profile.nickname, Profile.avatar_id)
            .join(Profile, Profile.user_id == Comment.author_id)
            .where(Comment.post_id == key, Comment.id < before)
            .order_by(Comment.id.desc())
            .limit(limit)
        )
        rows = self.session.execute(stmt).all()
        photos = self.photos(
            CommentPhoto,
            CommentPhoto.comment_id,
            [c.id for c, _, _ in rows if not c.deleted_at],
        )
        return [
            dict(
                fields(c, "id", "author_id", "parent_id", "deleted_at", "created_at"),
                author_name=name,
                avatar_id=avatar,
                body="评论已删除" if c.deleted_at else c.body,
                media_ids=photos.get(c.id, []),
            )
            for c, name, avatar in rows
        ]

    def like(self, user, key):
        self.session.execute(
            insert(PostLike).values(post_id=key, user_id=user).on_conflict_do_nothing()
        )

    def notices(self, user, before):
        return list(
            self.session.scalars(
                select(Notice)
                .where(Notice.recipient_id == user, Notice.id < before)
                .order_by(Notice.id.desc())
                .limit(40)
            )
        )

    def reports(self):
        query = (
            select(
                Report.id,
                Report.post_id,
                Report.message_id,
                Report.reason,
                Report.submission_id,
                func.coalesce(Post.title, Message.body).label("content"),
            )
            .outerjoin(Post, Post.id == Report.post_id)
            .outerjoin(Message, Message.id == Report.message_id)
            .where(Report.decision.is_(None))
            .order_by(Report.id)
            .limit(100)
        )
        items = [dict(r) for r in self.session.execute(query).mappings()]
        from ..models import MessagePhoto, SubmissionMedia

        pics = self.photos(
            SubmissionMedia,
            SubmissionMedia.submission_id,
            [r["submission_id"] for r in items if r["submission_id"]],
        )
        msg_pics = self.photos(
            MessagePhoto,
            MessagePhoto.message_id,
            [r["message_id"] for r in items if r["message_id"]],
        )
        drafts = {
            x.id: x
            for x in self.session.scalars(
                select(Submission).where(
                    Submission.id.in_(
                        list({r["submission_id"] for r in items if r["submission_id"]})
                    )
                )
            )
        }
        for r in items:
            draft = drafts.get(r["submission_id"])
            r["body"] = (
                "\n".join(filter(None, [draft.body, draft.city, draft.requirements]))
                if draft
                else ""
            )
            if draft:
                r["content"] = draft.title
            r["media_ids"] = (
                pics.get(r["submission_id"], [])
                if r["post_id"]
                else msg_pics.get(r["message_id"], [])
            )
        return items

    def report(self, **fields):
        self.session.execute(insert(Report).values(**fields).on_conflict_do_nothing())
