from sqlalchemy import String, and_, tuple_, cast, delete, exists, func, literal, or_, select, text, update
from sqlalchemy.dialects.postgresql import insert

from ..models import (
    Comment,
    CommentLike,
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
    ReportMedia,
    PostView,
    SharePet,
    Species,
    Submission,
)
from .base import Repository, fields


def community_visible():
    return and_(
        Post.author_hidden.is_(False),
        exists(select(1).select_from(Profile).where(
            Profile.user_id == Post.author_id, Profile.posts_public.is_(True)
        ).correlate(Post)),
    )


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
        author_id=None,
        before=None,
        search=None,
        city=None,
        sort="latest",
        seed=None,
        boundary=None,
        pinned_only=None,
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
                Profile.posts_public,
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
            .outerjoin(Pet, and_(Pet.id == func.coalesce(Listing.pet_id, SharePet.pet_id),
                or_(admin, Post.author_id == user, Profile.pets_public.is_(True))))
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
                access = community_visible() if key is None else or_(Post.author_id == user, community_visible())
                query = query.where(Post.closed.is_(False), Post.published_no > 0, access)
        if author_id is not None:
            query = query.where(Post.author_id == author_id)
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
        if search:
            matches = [Post.title.icontains(search, autoescape=True), Post.body.icontains(search, autoescape=True)]
            if admin:
                matches.extend([Submission.title.icontains(search, autoescape=True),
                                Submission.body.icontains(search, autoescape=True),
                                Profile.nickname.icontains(search, autoescape=True)])
                if search.isascii() and search.isdigit() and int(search) < 2**63:
                    matches.append(Post.id == int(search))
            query = query.where(or_(*matches))
        if city:
            local_city = func.coalesce(func.nullif(Post.location_city, ""), Listing.city)
            normalized = func.regexp_replace(func.regexp_replace(local_city, "^.*/", ""), "市$", "")
            query = query.where(normalized == city.rsplit("/", 1)[-1].removesuffix("市"))
        score = {"likes": likes, "comments": comments, "latest": Post.id}.get(sort)
        if sort == "random":
            score = func.md5(literal(seed) + cast(Post.id, String))
        if pinned_only is not None:
            query = query.where(Post.pin_order.is_not(None) if pinned_only else Post.pin_order.is_(None))
        if boundary:
            pair = tuple_(score, Post.id)
            query = query.where(pair > boundary if sort == "random" else pair < boundary)
        ordering = (score, Post.id) if sort == "random" else (score.desc(), Post.id.desc())
        if pinned_only:
            ordering = (Post.pin_order, Post.id)
        rows = self.session.execute(query.order_by(*ordering).limit(limit)).all()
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
            posts_public,
            listing,
            pet,
            species,
            nlikes,
            ncomments,
            has_liked,
            draft,
        ) in rows:
            item = fields(
                post, "id", "author_id", "kind", "title", "body", "location_name", "location_city", "created_at"
            )
            item.update(
                pin_order=post.pin_order,
                author_hidden=post.author_hidden,
                posts_public=posts_public,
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
            if not mine and not admin and not post.author_hidden and posts_public:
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
                    location_name=draft.location_name,
                    location_city=draft.location_city,
                    mention_ids=draft.mention_ids,
                    closed=post.closed,
                    deleted=bool(post.deleted_at),
                    decision_version=post.decision_version,
                    moderation_state=draft.state,
                    reason=draft.reason,
                    review_attempts=draft.attempts,
                    next_check_at=draft.available_at if draft.state in ("pending", "waiting") else None,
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

    def comments(self, key, before, limit, *, author_id=None):
        stmt = (
            select(Comment, Profile.nickname, Profile.avatar_id, Profile.city)
            .join(Profile, Profile.user_id == Comment.author_id)
            .where(Comment.id < before)
            .order_by(Comment.id.desc())
            .limit(limit)
        )
        if author_id is not None:
            stmt = stmt.where(Comment.author_id == author_id)
        else:
            stmt = stmt.where(Comment.post_id == key)
        rows = self.session.execute(stmt).all()
        photos = self.photos(
            CommentPhoto,
            CommentPhoto.comment_id,
            [c.id for c, _, _, _ in rows if not c.deleted_at],
        )
        return [
            dict(
                fields(c, "id", "post_id", "author_id", "parent_id", "deleted_at", "created_at"),
                author_name=name,
                avatar_id=avatar,
                author_city=city,
                body="评论已删除" if c.deleted_at else c.body,
                media_ids=photos.get(c.id, []),
            )
            for c, name, avatar, city in rows
        ]

    def ranked_comments(self, post_id, user, sort, boundary, limit):
        # A pinned reply becomes its own visible thread, with its original reply target.
        # Page individual rows so even one long conversation has a bounded response.
        sql = """
            WITH RECURSIVE tree AS (
                SELECT id, id AS thread_id, deleted_at FROM comments
                WHERE post_id = :post AND (parent_id IS NULL OR pinned)
                UNION ALL
                SELECT c.id, t.thread_id, c.deleted_at FROM tree t
                JOIN comments c ON c.parent_id = t.id AND c.post_id = :post
                WHERE NOT c.pinned
            ), totals AS (
                SELECT thread_id, count(*) FILTER (
                    WHERE id <> thread_id AND deleted_at IS NULL
                ) AS replies FROM tree GROUP BY thread_id
            ), ranked AS (
                SELECT root.id AS thread_id, root.pinned, CASE :sort
                    WHEN 'likes' THEN (SELECT count(*) FROM comment_likes WHERE comment_id = root.id)
                    WHEN 'replies' THEN totals.replies
                    ELSE root.id END AS score
                FROM totals JOIN comments root ON root.id = totals.thread_id
            )
            SELECT c.id, c.post_id, c.author_id, c.parent_id, c.created_at, c.deleted_at,
                   CASE WHEN c.deleted_at IS NULL THEN c.body ELSE '评论已删除' END AS body,
                   p.nickname AS author_name, p.city AS author_city, p.avatar_id,
                   target.nickname AS reply_to_name, c.pinned, r.thread_id,
                   (SELECT count(*) FROM comment_likes WHERE comment_id = c.id) AS like_count,
                   EXISTS(SELECT FROM comment_likes WHERE comment_id = c.id AND user_id = :viewer) AS liked,
                   r.pinned AS thread_pinned, r.score
            FROM ranked r JOIN tree t USING (thread_id) JOIN comments c ON c.id = t.id
            JOIN profiles p ON p.user_id = c.author_id
            LEFT JOIN comments parent ON parent.id = c.parent_id
            LEFT JOIN profiles target ON target.user_id = parent.author_id
        """
        params = dict(post=post_id, viewer=user, sort=sort, limit=limit + 1)
        if boundary:
            sql += """ WHERE (r.pinned, r.score, r.thread_id, -c.id)
                              < (:pinned, :score, :root, :negative_id)"""
            pinned, score, root, last = boundary
            params.update(pinned=bool(pinned), score=score, root=root, negative_id=-last)
        sql += " ORDER BY r.pinned DESC, r.score DESC, r.thread_id DESC, c.id ASC LIMIT :limit"
        rows = [dict(row) for row in self.session.execute(text(sql), params).mappings()]
        after = None
        if len(rows) > limit:
            rows.pop()
            last = rows[-1]
            after = f"{int(last['thread_pinned'])}:{last['score']}:{last['thread_id']}:{last['id']}"
        photos = self.photos(CommentPhoto, CommentPhoto.comment_id, [r["id"] for r in rows if not r["deleted_at"]])
        for row in rows:
            row.pop("score")
            row.pop("thread_pinned")
            row["media_ids"] = photos.get(row["id"], [])
        return rows, after

    def set_comment_pin(self, item, enabled):
        if enabled and not item.pinned:
            self.session.execute(update(Comment).where(
                Comment.post_id == item.post_id, Comment.pinned.is_(True)
            ).values(pinned=False))
        item.pinned = enabled

    def set_comment_like(self, item, user, enabled):
        if enabled:
            self.session.execute(insert(CommentLike).values(
                comment_id=item.id, user_id=user
            ).on_conflict_do_nothing())
        else:
            self.remove(CommentLike, (item.id, user))

    def like(self, user, key):
        return self.session.scalar(
            insert(PostLike).values(post_id=key, user_id=user).on_conflict_do_nothing()
            .returning(PostLike.user_id)
        )

    def delete_notice(self, user, key):
        self.session.execute(delete(Notice).where(Notice.id == key, Notice.recipient_id == user))

    def unread_notices(self, user):
        return dict(self.session.execute(
            select(Notice.kind, func.count()).where(
                Notice.recipient_id == user, Notice.read_at.is_(None)
            ).group_by(Notice.kind)
        ).all())

    def notices(self, user, before, kinds=None):
        stmt = (
            select(Notice, Profile.nickname, Profile.avatar_id, Comment.body, Post.title,
                   PostPhoto.media_id, Post.published_no)
            .join(Profile, Profile.user_id == Notice.actor_id)
            .outerjoin(Post, (Post.id == Notice.post_id) & Post.deleted_at.is_(None)
                       & Post.closed.is_(False) & (Post.published_no > 0)
                       & community_visible()
                       & ~exists().where(Listing.post_id == Post.id, Listing.status == "withdrawn"))
            .outerjoin(PostPhoto, (PostPhoto.post_id == Post.id) & (PostPhoto.position == 0))
            .outerjoin(Comment, (Comment.id == Notice.comment_id) & (Comment.post_id == Post.id)
                       & Comment.deleted_at.is_(None))
            .where(Notice.recipient_id == user, Notice.id < before)
        )
        if kinds:
            stmt = stmt.where(Notice.kind.in_(kinds))
        return self.session.execute(stmt.order_by(Notice.id.desc()).limit(40)).all()

    def reports(self):
        query = (
            select(
                Report.id,
                Report.post_id,
                Report.message_id,
                Report.target_user_id,
                Report.reason,
                Report.reason_codes,
                Report.submission_id,
                func.coalesce(Post.title, Message.body, Profile.nickname).label("content"),
                Profile.nickname.label("target_nickname"),
            )
            .outerjoin(Post, Post.id == Report.post_id)
            .outerjoin(Message, Message.id == Report.message_id)
            .outerjoin(Profile, Profile.user_id == Report.target_user_id)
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
        evidence = self.photos(ReportMedia, ReportMedia.report_id, [r["id"] for r in items])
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
            r["evidence_media_ids"] = evidence.get(r["id"], [])
        return items

    def report(self, **fields):
        result = self.session.execute(insert(Report).values(**fields).on_conflict_do_nothing().returning(Report.id))
        return result.scalar_one_or_none()

    def record_view(self, user, post):
        if not user or user == post.author_id:
            return
        self.session.execute(insert(PostView).values(user_id=user, post_id=post.id, title=post.title)
            .on_conflict_do_update(index_elements=[PostView.user_id, PostView.post_id],
                set_={"viewed_at": func.now(), "title": post.title}))

    def available_posts(self, viewer):
        return and_(Post.deleted_at.is_(None), Post.closed.is_(False), Post.published_no > 0,
            or_(Post.author_id == viewer, community_visible()),
            ~exists().where(Listing.post_id == Post.id, Listing.status == "withdrawn"))

    def views(self, user, viewer, before=None, limit=30):
        available = self.available_posts(viewer).label("available")
        query = (select(PostView, available).outerjoin(Post, Post.id == PostView.post_id)
                 .where(PostView.user_id == user))
        if before:
            viewed_at, post_id = before
            query = query.where((PostView.viewed_at < viewed_at) |
                ((PostView.viewed_at == viewed_at) & (PostView.post_id < post_id)))
        if viewer != user:
            query = query.where(self.available_posts(0))
        rows = self.session.execute(query.order_by(PostView.viewed_at.desc(), PostView.post_id.desc()).limit(limit)).all()
        return [dict(id=view.post_id, title=view.title if available else "帖子已隐藏、下架或删除",
                     viewed_at=view.viewed_at, unavailable=not available) for view, available in rows]

    def user_comments(self, user, before=0, limit=30):
        query = select(Comment.id, Comment.post_id, Comment.body, Comment.created_at,
            Post.title, self.available_posts(user).label("available"))
        query = query.join(Post, Post.id == Comment.post_id).where(Comment.author_id == user, Comment.deleted_at.is_(None))
        if before:
            query = query.where(Comment.id < before)
        rows = self.session.execute(query.order_by(Comment.id.desc()).limit(limit)).mappings()
        return [dict(id=row.id, post_id=row.post_id, body=row.body, created_at=row.created_at,
                title=row.title if row.available else "帖子已隐藏、下架或删除", unavailable=not row.available)
                for row in rows]
