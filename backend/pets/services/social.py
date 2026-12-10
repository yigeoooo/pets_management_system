from ..models import Block, Follow, Friendship, Profile
from ..repositories.social import SocialRepository
from ..support import ApiError
from .common import notify, now


def lock_contact(repo: SocialRepository, user: int, peer: int, allow_block=False):
    if peer == user:
        raise ApiError("请选择其他用户")
    if not repo.get(Profile, peer):
        raise ApiError("该用户不存在", 404)
    pair = repo.lock_pair(user, peer)
    if not allow_block and repo.blocked(user, peer):
        raise ApiError("用户之间已屏蔽", 403)
    return pair


class Relations:
    def __init__(self, repo: SocialRepository, user: int):
        self.repo, self.user = repo, user

    def contacts(self, status):
        return self.repo.contacts(self.user, status)

    def blocks(self):
        return self.repo.blocks(self.user)

    def follow(self, peer, enabled):
        lock_contact(self.repo, self.user, peer, allow_block=not enabled)
        if not enabled:
            self.repo.remove(Follow, (self.user, peer))
        elif not self.repo.get(Follow, (self.user, peer)):
            self.repo.add(Follow, follower_id=self.user, followed_id=peer)

    def accept(self, peer, pair, relation):
        relation.status, relation.updated_at = "accepted", now()
        for follower, followed in ((self.user, peer), (peer, self.user)):
            if not self.repo.get(Follow, (follower, followed)):
                self.repo.add(Follow, follower_id=follower, followed_id=followed)
        conversation = self.repo.conversation(pair)
        if conversation:
            conversation.status = "accepted"
        notify(self.repo, self.user, peer, "friend_accepted")

    def request(self, peer):
        pair = lock_contact(self.repo, self.user, peer)
        relation = self.repo.relation(pair)
        if relation and relation.status == "accepted":
            return {"status": "accepted"}, 200
        if relation and relation.status == "pending":
            if relation.requester_id == self.user:
                raise ApiError("好友申请已发送", 409)
            self.accept(peer, pair, relation)
            return {"status": "accepted"}, 200
        if relation:
            relation.status, relation.requester_id, relation.updated_at = (
                "pending",
                self.user,
                now(),
            )
        else:
            self.repo.add(
                Friendship,
                user_low=pair[0],
                user_high=pair[1],
                requester_id=self.user,
                status="pending",
            )
        notify(self.repo, self.user, peer, "friend_request")
        return {"status": "pending"}, 201

    def decide(self, peer, status):
        pair = lock_contact(self.repo, self.user, peer)
        relation = self.repo.relation(pair)
        if (
            not relation
            or relation.status != "pending"
            or relation.requester_id != peer
        ):
            raise ApiError("好友申请不存在或已处理", 409)
        if status == "accepted":
            self.accept(peer, pair, relation)
        else:
            relation.status, relation.updated_at = "declined", now()

    def remove(self, peer):
        pair = lock_contact(self.repo, self.user, peer)
        relation = self.repo.relation(pair)
        if relation and relation.status == "accepted":
            relation.status, relation.updated_at = "removed", now()
            self.reset_conversation(pair)

    def reset_conversation(self, pair):
        conversation = self.repo.conversation(pair)
        if conversation:
            conversation.status = "new"
            conversation.request_after_id = self.repo.last_id(conversation.id)

    def block(self, peer, enable):
        pair = lock_contact(self.repo, self.user, peer, allow_block=True)
        if not enable:
            self.repo.remove(Block, (self.user, peer))
            return
        if not self.repo.get(Block, (self.user, peer)):
            self.repo.add(Block, blocker_id=self.user, blocked_id=peer)
        self.repo.remove(Follow, (self.user, peer))
        self.repo.remove(Follow, (peer, self.user))
        relation = self.repo.relation(pair)
        if relation:
            relation.status, relation.updated_at = "removed", now()
        self.reset_conversation(pair)
