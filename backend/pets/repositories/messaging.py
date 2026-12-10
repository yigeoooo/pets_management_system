from sqlalchemy import and_, case, func, or_, select, true
from sqlalchemy.dialects.postgresql import insert

from ..models import (
    Conversation,
    ConversationInboxHide,
    Listing,
    Message,
    MessageUserHide,
    MessagePhoto,
    Post,
    Profile,
    ReadCursor,
)
from .social import SocialRepository, is_blocked, peer_column


def visible_to(user):
    return ~select(MessageUserHide.message_id).where(
        MessageUserHide.message_id == Message.id, MessageUserHide.user_id == user
    ).correlate(Message).exists()


class MessageRepository(SocialRepository):
    def hide_message(self, user, key):
        self.session.execute(insert(MessageUserHide).values(
            message_id=key, user_id=user
        ).on_conflict_do_nothing())

    def inbox(self, viewer):
        c = Conversation
        peer = peer_column(c, viewer)
        latest = (
            select(
                Message.id.label("message_id"),
                case(
                    (Message.hidden_at.is_(None), Message.body), else_="消息已隐藏"
                ).label("body"),
                Message.created_at,
            )
            .where(Message.conversation_id == c.id, visible_to(viewer))
            .order_by(Message.id.desc())
            .limit(1)
            .lateral()
        )
        unread = (
            select(func.count(Message.id))
            .where(
                Message.conversation_id == c.id,
                visible_to(viewer),
                Message.sender_id != viewer,
                Message.id > func.coalesce(ReadCursor.last_message_id, 0),
            )
            .correlate(c, ReadCursor)
            .scalar_subquery()
        )
        query = (
            select(
                c.id,
                c.status,
                c.initiator_id,
                Profile.user_id.label("peer_id"),
                Profile.nickname.label("peer_name"),
                Profile.avatar_id.label("peer_avatar_id"),
                latest.c.body.label("last_message"),
                latest.c.message_id.label("last_message_id"),
                latest.c.created_at.label("last_message_at"),
                unread.label("unread_count"),
            )
            .select_from(c)
            .join(Profile, Profile.user_id == peer)
            .outerjoin(latest, true())
            .outerjoin(
                ReadCursor,
                and_(ReadCursor.conversation_id == c.id, ReadCursor.user_id == viewer),
            )
            .where(
                or_(c.user_low == viewer, c.user_high == viewer),
                ~is_blocked(viewer, Profile.user_id),
                ~select(ConversationInboxHide.conversation_id)
                .where(
                    ConversationInboxHide.conversation_id == c.id,
                    ConversationInboxHide.user_id == viewer,
                    ConversationInboxHide.hidden_through_message_id
                    >= func.coalesce(latest.c.message_id, 0),
                )
                .exists(),
            )
            .order_by(latest.c.created_at.desc().nulls_last(), c.id.desc())
        )
        return [dict(row) for row in self.session.execute(query).mappings()]

    def hide_for_user(self, conversation, user):
        latest = self.session.scalar(
            select(func.max(Message.id)).where(Message.conversation_id == conversation)
        ) or 0
        stmt = insert(ConversationInboxHide).values(
            conversation_id=conversation,
            user_id=user,
            hidden_through_message_id=latest,
        )
        self.session.execute(
            stmt.on_conflict_do_update(
                index_elements=[
                    ConversationInboxHide.conversation_id,
                    ConversationInboxHide.user_id,
                ],
                set_={"hidden_through_message_id": stmt.excluded.hidden_through_message_id},
            )
        )

    def duplicate(self, conversation, user, client_id):
        return self.session.scalar(
            select(Message.id).where(
                Message.conversation_id == conversation,
                Message.sender_id == user,
                Message.client_id == client_id,
            )
        )

    def history(self, user, conversation, boundary, forward):
        from .content import community_visible

        available = and_(
            Message.hidden_at.is_(None),
            Post.deleted_at.is_(None),
            Post.closed.is_(False),
            Post.published_no > 0,
            or_(Post.author_id == user, community_visible()),
            or_(Listing.status.is_(None), Listing.status != "withdrawn"),
        )
        query = (
            select(
                Message.id,
                Message.sender_id,
                Profile.avatar_id,
                Message.created_at,
                Message.hidden_at,
                case(
                    (Message.hidden_at.is_(None), Message.body), else_="消息已隐藏"
                ).label("body"),
                case((available, Post.id)).label("post_id"),
                and_(Message.hidden_at.is_(None), Message.post_id.is_not(None)).label("has_post"),
                case((available, Post.title)).label("post_title"),
            )
            .select_from(Message)
            .join(Profile, Profile.user_id == Message.sender_id)
            .outerjoin(Post, Post.id == Message.post_id)
            .outerjoin(Listing, Listing.post_id == Post.id)
            .where(Message.conversation_id == conversation, visible_to(user))
        )
        query = (
            query.where(Message.id > boundary).order_by(Message.id)
            if forward
            else query.where(Message.id < boundary).order_by(Message.id.desc())
        )
        rows = [dict(row) for row in self.session.execute(query.limit(50)).mappings()]
        photos = self.photos(
            MessagePhoto,
            MessagePhoto.message_id,
            [row["id"] for row in rows if not row["hidden_at"]],
        )
        for row in rows:
            row.pop("hidden_at")
            row["media_ids"] = photos.get(row["id"], [])
        return rows

    def mark_read(self, conversation, user, last):
        stmt = insert(ReadCursor).values(
            conversation_id=conversation, user_id=user, last_message_id=last
        )
        self.session.execute(
            stmt.on_conflict_do_update(
                index_elements=[ReadCursor.conversation_id, ReadCursor.user_id],
                set_={
                    "last_message_id": func.greatest(ReadCursor.last_message_id, last)
                },
            )
        )
