from sqlalchemy import func, select, text
from sqlalchemy.dialects.postgresql import insert

from ..models import LoginSession, Profile, User
from .base import Repository
from .social import is_blocked


class AccountRepository(Repository):
    def profile_counts(self, user):
        query = text("""
            WITH visible_posts AS NOT MATERIALIZED (
                SELECT id, author_id FROM posts
                WHERE deleted_at IS NULL AND NOT closed AND published_no > 0
            )
            SELECT
                (SELECT count(*) FROM user_follows WHERE follower_id = :user) AS following_count,
                (SELECT count(*) FROM user_follows WHERE followed_id = :user) AS follower_count,
                (SELECT count(*) FROM comments c JOIN visible_posts p ON p.id = c.post_id
                 LEFT JOIN comments parent ON parent.id = c.parent_id
                 WHERE c.deleted_at IS NULL AND c.author_id <> :user
                   AND (p.author_id = :user OR parent.author_id = :user)) AS received_comments,
                (SELECT count(*) FROM post_likes l JOIN visible_posts p ON p.id = l.post_id
                 WHERE p.author_id = :user AND l.user_id <> :user)
                + (SELECT count(*) FROM comment_likes l JOIN comments c ON c.id = l.comment_id
                   JOIN visible_posts p ON p.id = c.post_id
                   WHERE c.author_id = :user AND c.deleted_at IS NULL AND l.user_id <> :user)
                AS received_likes
        """)
        return dict(self.session.execute(query, {"user": user}).mappings().one())

    def login_user(self, openid, nickname):
        existing = self.session.scalar(select(User.id).where(User.openid == openid))
        if existing is not None:
            return existing
        stmt = insert(User).values(openid=openid)
        key = self.session.scalar(
            stmt.on_conflict_do_update(
                index_elements=[User.openid], set_={"openid": stmt.excluded.openid}
            ).returning(User.id)
        )
        self.session.execute(
            insert(Profile)
            .values(user_id=key, nickname=nickname)
            .on_conflict_do_nothing()
        )
        return key

    def token_owner(self, digest):
        return self.session.scalar(
            select(LoginSession.user_id).where(
                LoginSession.token_hash == digest, LoginSession.expires_at > func.now()
            )
        )

    def search(self, user, name):
        query = (
            select(Profile.user_id, Profile.nickname, Profile.avatar_id, Profile.city, User.account_number)
            .join(User, User.id == Profile.user_id)
            .where(
                Profile.user_id != user,
                (Profile.nickname.icontains(name, autoescape=True) | (User.account_number == name)),
                ~is_blocked(user, Profile.user_id),
            )
            .order_by((User.account_number == name).desc(), Profile.nickname, Profile.user_id)
            .limit(30)
        )
        return [dict(row) for row in self.session.execute(query).mappings()]
