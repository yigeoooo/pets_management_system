from sqlalchemy import and_, case, exists, func, or_, select

from ..models import Block, Conversation, Friendship, Message, Profile, User
from .base import Repository


def peer_column(model, viewer):
    return case((model.user_low == viewer, model.user_high), else_=model.user_low)


def is_blocked(user, peer):
    return exists().where(
        or_(
            and_(Block.blocker_id == user, Block.blocked_id == peer),
            and_(Block.blocker_id == peer, Block.blocked_id == user),
        )
    )


class SocialRepository(Repository):
    def lock_pair(self, a, b):
        low, high = sorted((a, b))
        self.session.scalar(
            select(
                func.pg_advisory_xact_lock(
                    func.hashtextextended(f"user-pair:{low}:{high}", 0)
                )
            )
        )
        return low, high

    def blocked(self, user, peer):
        return self.session.scalar(select(is_blocked(user, peer)))

    def relation(self, pair):
        return self.get(Friendship, pair)

    def conversation(self, pair):
        return self.session.scalar(
            select(Conversation).where(
                Conversation.user_low == pair[0], Conversation.user_high == pair[1]
            )
        )

    def contacts(self, user, status):
        f = Friendship
        query = (
            select(
                Profile.user_id,
                Profile.nickname,
                User.account_number,
                Profile.avatar_id,
                f.user_low,
                f.user_high,
                f.requester_id,
                f.status,
                f.updated_at,
            )
            .select_from(Profile).join(User, User.id == Profile.user_id)
            .join(f, Profile.user_id == peer_column(f, user))
            .where(
                or_(f.user_low == user, f.user_high == user),
                f.status == status,
                ~is_blocked(user, Profile.user_id),
            )
            .order_by(f.updated_at.desc())
        )
        return [dict(row) for row in self.session.execute(query).mappings()]

    def blocks(self, user):
        stmt = (
            select(Profile.user_id, Profile.nickname)
            .join(Block, Block.blocked_id == Profile.user_id)
            .where(Block.blocker_id == user)
            .order_by(Profile.nickname)
        )
        return [dict(row) for row in self.session.execute(stmt).mappings()]

    def last_id(self, conversation):
        return (
            self.session.scalar(
                select(func.max(Message.id)).where(
                    Message.conversation_id == conversation
                )
            )
            or 0
        )
