from ..models import Conversation, Message, MessagePhoto, Profile
from ..repositories.messaging import MessageRepository
from ..support import ApiError, integer, string, uuid
from .common import photos
from .content import visible_post
from .social import lock_contact


class Messaging:
    def __init__(self, repo: MessageRepository, user: int):
        self.repo, self.user = repo, user

    def inbox(self):
        return self.repo.inbox(self.user)

    def participant(self, key):
        row = self.repo.get(Conversation, key)
        if not row or self.user not in (row.user_low, row.user_high):
            raise ApiError("会话不存在", 404)
        peer = row.user_high if self.user == row.user_low else row.user_low
        lock_contact(self.repo, self.user, peer)
        self.repo.refresh(row)
        return row

    def send(self, peer, data):
        pair = lock_contact(self.repo, self.user, peer)
        client_id = uuid(data.get("client_id"))
        conversation = self.repo.conversation(pair)
        if conversation:
            duplicate = self.repo.duplicate(conversation.id, self.user, client_id)
            if duplicate:
                return self.receipt(conversation, duplicate), 200
        content = string(data, "body", 2000)
        images = photos(self.repo, self.user, data, 4)
        post_id = integer(data["post_id"]) if data.get("post_id") else None
        if not content and not images and not post_id:
            raise ApiError("消息需包含文字或图片")
        if post_id:
            post, listing = visible_post(self.repo, self.user, post_id, contact=True)
            if not listing or post.author_id != peer:
                raise ApiError("请选择该领养帖的发布者")
        if not conversation or conversation.status == "new":
            relation = self.repo.relation(pair)
            friend = relation and relation.status == "accepted"
            if not friend and not self.repo.get(Profile, peer).accepts_strangers:
                raise ApiError("对方暂不接收陌生人私信", 403)
            status = "accepted" if friend else "pending"
            if conversation:
                conversation.status, conversation.initiator_id = status, self.user
            else:
                conversation = self.repo.add(
                    Conversation,
                    user_low=pair[0],
                    user_high=pair[1],
                    initiator_id=self.user,
                    status=status,
                )
        elif conversation.status == "declined":
            raise ApiError("该消息请求已拒绝", 403)
        elif conversation.status == "pending":
            raise ApiError("等待对方接受消息请求", 409)
        msg = self.repo.add(
            Message,
            conversation_id=conversation.id,
            sender_id=self.user,
            client_id=client_id,
            body=content,
            post_id=post_id,
        )
        self.repo.replace_photos(MessagePhoto, MessagePhoto.message_id, msg.id, images)
        return self.receipt(conversation, msg.id), 201

    @staticmethod
    def receipt(conversation, key):
        return {
            "conversation_id": conversation.id,
            "message_id": key,
            "status": conversation.status,
        }

    def respond(self, key, accept):
        conversation = self.participant(key)
        if conversation.status != "pending" or conversation.initiator_id == self.user:
            raise ApiError("该消息请求已处理或无法操作", 409)
        conversation.status = "accepted" if accept else "declined"

    def history(self, key, boundary, forward):
        conversation = self.participant(key)
        rows = self.repo.history(key, boundary, forward)
        if rows:
            self.repo.mark_read(key, self.user, max(r["id"] for r in rows))
        return rows, conversation
