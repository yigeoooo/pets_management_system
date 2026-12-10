"""Runtime ORM mappings. Versioned PostgreSQL migrations own the schema."""

from datetime import date, datetime
from uuid import UUID

from sqlalchemy import (
    BigInteger,
    DateTime,
    FetchedValue,
    ForeignKey,
    SmallInteger,
    Text,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column
from sqlalchemy.dialects.postgresql import ARRAY, JSONB


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"
    moderator: Mapped[bool] = mapped_column(server_default=FetchedValue())
    ban_reason: Mapped[str | None]
    account_version: Mapped[int] = mapped_column(server_default=FetchedValue())

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    account_number: Mapped[str] = mapped_column(Text, server_default=FetchedValue())
    openid: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=FetchedValue()
    )


class LoginSession(Base):
    __tablename__ = "sessions"

    token_hash: Mapped[bytes] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("users.id"))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class Media(Base):
    __tablename__ = "media"

    id: Mapped[UUID] = mapped_column(primary_key=True)
    uploader_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("users.id"))
    content_type: Mapped[str] = mapped_column(Text)
    byte_size: Mapped[int]
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=FetchedValue()
    )


class Profile(Base):
    __tablename__ = "profiles"

    user_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("users.id"), primary_key=True
    )
    nickname: Mapped[str] = mapped_column(Text)
    avatar_id: Mapped[UUID | None] = mapped_column(ForeignKey("media.id"))
    cover_id: Mapped[UUID | None] = mapped_column(ForeignKey("media.id"))
    bio: Mapped[str] = mapped_column(Text, server_default=FetchedValue())
    city: Mapped[str] = mapped_column(Text, server_default=FetchedValue())
    accepts_strangers: Mapped[bool] = mapped_column(server_default=FetchedValue())
    posts_public: Mapped[bool] = mapped_column(server_default=FetchedValue())
    pets_public: Mapped[bool] = mapped_column(server_default=FetchedValue())
    history_public: Mapped[bool] = mapped_column(server_default=FetchedValue())


class Species(Base):
    __tablename__ = "pet_species"

    code: Mapped[str] = mapped_column(Text, primary_key=True)
    label: Mapped[str] = mapped_column(Text)


class Pet(Base):
    __tablename__ = "pets"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    name: Mapped[str] = mapped_column(Text)
    species_code: Mapped[str] = mapped_column(Text, ForeignKey("pet_species.code"))
    breed: Mapped[str] = mapped_column(Text, server_default=FetchedValue())
    sex: Mapped[str] = mapped_column(Text)
    birth_date: Mapped[date | None]
    description: Mapped[str] = mapped_column(Text, server_default=FetchedValue())
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Ownership(Base):
    __tablename__ = "pet_ownerships"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    pet_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("pets.id"))
    user_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("users.id"))
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=FetchedValue()
    )
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class PetPhoto(Base):
    __tablename__ = "pet_media"

    pet_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("pets.id"), primary_key=True
    )
    position: Mapped[int] = mapped_column(SmallInteger, primary_key=True)
    media_id: Mapped[UUID] = mapped_column(ForeignKey("media.id"))


class Post(Base):
    pin_order: Mapped[int | None]
    __tablename__ = "posts"
    location_name: Mapped[str] = mapped_column(Text, server_default=FetchedValue())
    location_city: Mapped[str] = mapped_column(Text, server_default=FetchedValue())

    submission_no: Mapped[int] = mapped_column(server_default=FetchedValue())
    published_no: Mapped[int] = mapped_column(server_default=FetchedValue())
    closed: Mapped[bool] = mapped_column(server_default=FetchedValue())
    author_hidden: Mapped[bool] = mapped_column(server_default=FetchedValue())
    decision_version: Mapped[int] = mapped_column(server_default=FetchedValue())

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    author_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("users.id"))
    kind: Mapped[str] = mapped_column(Text)
    title: Mapped[str] = mapped_column(Text)
    body: Mapped[str] = mapped_column(Text, server_default=FetchedValue())
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=FetchedValue()
    )
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class SharePet(Base):
    __tablename__ = "share_pets"

    post_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("posts.id"), primary_key=True
    )
    pet_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("pets.id"))


class PostPhoto(Base):
    __tablename__ = "post_media"

    post_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("posts.id"), primary_key=True
    )
    position: Mapped[int] = mapped_column(SmallInteger, primary_key=True)
    media_id: Mapped[UUID] = mapped_column(ForeignKey("media.id"))


class Comment(Base):
    __tablename__ = "comments"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    post_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("posts.id"))
    author_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("users.id"))
    parent_id: Mapped[int | None] = mapped_column(BigInteger)
    body: Mapped[str] = mapped_column(Text, server_default=FetchedValue())
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=FetchedValue()
    )
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


    pinned: Mapped[bool] = mapped_column(server_default=FetchedValue())


class CommentLike(Base):
    __tablename__ = "comment_likes"

    comment_id: Mapped[int] = mapped_column(ForeignKey("comments.id"), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), primary_key=True)


class CommentPhoto(Base):
    __tablename__ = "comment_media"

    comment_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("comments.id"), primary_key=True
    )
    position: Mapped[int] = mapped_column(SmallInteger, primary_key=True)
    media_id: Mapped[UUID] = mapped_column(ForeignKey("media.id"))


class PostLike(Base):
    __tablename__ = "post_likes"

    post_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("posts.id"), primary_key=True
    )
    user_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("users.id"), primary_key=True
    )


class Listing(Base):
    __tablename__ = "adoption_listings"

    post_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("posts.id"), primary_key=True
    )
    pet_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("pets.id"))
    city: Mapped[str] = mapped_column(Text)
    requirements: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(Text, server_default=FetchedValue())
    version: Mapped[int] = mapped_column(server_default=FetchedValue())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=FetchedValue()
    )


class Follow(Base):
    __tablename__ = "user_follows"

    follower_id: Mapped[int] = mapped_column(ForeignKey("users.id"), primary_key=True)
    followed_id: Mapped[int] = mapped_column(ForeignKey("users.id"), primary_key=True)


class Friendship(Base):
    __tablename__ = "friendships"

    user_low: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("users.id"), primary_key=True
    )
    user_high: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("users.id"), primary_key=True
    )
    requester_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("users.id"))
    status: Mapped[str] = mapped_column(Text)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=FetchedValue()
    )


class Block(Base):
    __tablename__ = "user_blocks"

    blocker_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("users.id"), primary_key=True
    )
    blocked_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("users.id"), primary_key=True
    )


class Conversation(Base):
    __tablename__ = "conversations"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    user_low: Mapped[int] = mapped_column(BigInteger, ForeignKey("users.id"))
    user_high: Mapped[int] = mapped_column(BigInteger, ForeignKey("users.id"))
    initiator_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("users.id"))
    status: Mapped[str] = mapped_column(Text)
    request_after_id: Mapped[int] = mapped_column(
        BigInteger, server_default=FetchedValue()
    )


class ConversationInboxHide(Base):
    __tablename__ = "conversation_inbox_hides"
    conversation_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("conversations.id"), primary_key=True
    )
    user_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("users.id"), primary_key=True
    )
    hidden_through_message_id: Mapped[int] = mapped_column(BigInteger)


class Message(Base):
    __tablename__ = "messages"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    conversation_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("conversations.id")
    )
    sender_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("users.id"))
    client_id: Mapped[UUID]
    body: Mapped[str] = mapped_column(Text, server_default=FetchedValue())
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=FetchedValue()
    )
    post_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("posts.id"))
    hidden_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class MessageUserHide(Base):
    __tablename__ = "message_user_hides"

    message_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("messages.id"), primary_key=True)
    user_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("users.id"), primary_key=True)


class MessagePhoto(Base):
    __tablename__ = "message_media"

    message_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("messages.id"), primary_key=True
    )
    position: Mapped[int] = mapped_column(SmallInteger, primary_key=True)
    media_id: Mapped[UUID] = mapped_column(ForeignKey("media.id"))


class ReadCursor(Base):
    __tablename__ = "conversation_reads"

    conversation_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("conversations.id"), primary_key=True
    )
    user_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("users.id"), primary_key=True
    )
    last_message_id: Mapped[int] = mapped_column(BigInteger)


class WechatSubscription(Base):
    __tablename__ = "wechat_subscriptions"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    user_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("users.id"))
    template_id: Mapped[str] = mapped_column(Text)
    event_data: Mapped[dict | None] = mapped_column(JSONB(none_as_null=True))
    available_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=FetchedValue())
    attempts: Mapped[int] = mapped_column(SmallInteger, server_default=FetchedValue())


class Notice(Base):
    __tablename__ = "notifications"
    detail: Mapped[str] = mapped_column(Text, server_default=FetchedValue())

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    recipient_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("users.id"))
    actor_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("users.id"))
    kind: Mapped[str] = mapped_column(Text)
    post_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("posts.id"))
    message_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("messages.id"))
    comment_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("comments.id"))
    report_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("reports.id"))
    conversation_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("conversations.id"))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=FetchedValue()
    )
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Report(Base):
    __tablename__ = "reports"
    submission_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("post_submissions.id")
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    reporter_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("users.id"))
    post_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("posts.id"))
    message_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("messages.id")
    )
    target_user_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("users.id"))
    reason_codes: Mapped[list[str]] = mapped_column(ARRAY(Text), server_default=FetchedValue())
    reason: Mapped[str] = mapped_column(Text)
    decision: Mapped[str | None] = mapped_column(Text)
    reviewer_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=FetchedValue()
    )
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ReportMedia(Base):
    __tablename__ = "report_media"
    report_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("reports.id"), primary_key=True)
    position: Mapped[int] = mapped_column(SmallInteger, primary_key=True)
    media_id: Mapped[UUID] = mapped_column(ForeignKey("media.id"))


class PostView(Base):
    __tablename__ = "post_views"
    user_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("users.id"), primary_key=True)
    post_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    viewed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=FetchedValue())
    title: Mapped[str] = mapped_column(Text)


class Submission(Base):
    __tablename__ = "post_submissions"
    mention_ids: Mapped[list[int]] = mapped_column(ARRAY(BigInteger), server_default=FetchedValue())
    location_name: Mapped[str] = mapped_column(Text, server_default=FetchedValue())
    location_city: Mapped[str] = mapped_column(Text, server_default=FetchedValue())
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    post_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("posts.id"))
    version: Mapped[int]
    title: Mapped[str]
    body: Mapped[str]
    city: Mapped[str]
    requirements: Mapped[str]
    state: Mapped[str]
    reason: Mapped[str] = mapped_column(server_default=FetchedValue())
    attempts: Mapped[int] = mapped_column(server_default=FetchedValue())
    available_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=FetchedValue()
    )


class SubmissionMedia(Base):
    __tablename__ = "submission_media"
    submission_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("post_submissions.id"), primary_key=True
    )
    position: Mapped[int] = mapped_column(SmallInteger, primary_key=True)
    media_id: Mapped[UUID] = mapped_column(ForeignKey("media.id"))
    trace_id: Mapped[str | None]
    verdict: Mapped[str | None]


class SubmissionMediaRetry(Base):
    __tablename__ = "submission_media_retries"
    trace_id: Mapped[str] = mapped_column(primary_key=True)
    submission_id: Mapped[int] = mapped_column(BigInteger)
    position: Mapped[int] = mapped_column(SmallInteger)


class ModerationAction(Base):
    __tablename__ = "moderation_actions"
    target_user_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("users.id")
    )
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    post_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("posts.id"))
    report_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("reports.id"))
    reviewer_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("users.id"))
    action: Mapped[str]
    reason: Mapped[str]
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=FetchedValue()
    )
