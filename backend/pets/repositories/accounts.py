from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert

from ..models import LoginSession, Profile, User
from .base import Repository
from .social import is_blocked


class AccountRepository(Repository):
    def login_user(self, openid, nickname):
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
            select(Profile.user_id, Profile.nickname, Profile.avatar_id, Profile.city)
            .where(
                Profile.user_id != user,
                Profile.nickname.icontains(name, autoescape=True),
                ~is_blocked(user, Profile.user_id),
            )
            .order_by(Profile.nickname, Profile.user_id)
            .limit(30)
        )
        return [dict(row) for row in self.session.execute(query).mappings()]
