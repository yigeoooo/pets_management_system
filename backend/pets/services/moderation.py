from flask import current_app
from sqlalchemy import select

from ..database import session
from ..models import (
    Conversation,
    Message,
    ModerationAction,
    Post,
    Profile,
    Report,
    User,
)
from ..repositories.content import ContentRepository
from ..support import ApiError, choice, integer, string
from .common import now
from .content import visible_post
from .submissions import decide_submission, notice, revision


def is_admin(user):
    record = session().get(User, user)
    return bool(
        record
        and not record.ban_reason
        and (
            record.moderator
            or str(user)
            in {
                v.strip()
                for v in current_app.config.get("MODERATOR_USER_IDS", "").split(",")
            }
        )
    )


class Moderation:
    def __init__(self, repo: ContentRepository, user: int):
        self.repo, self.user = repo, user

    def report(self, data):
        kind = choice(data, "kind", ("post", "message"))
        target = integer(data.get("target_id"))
        if kind == "post":
            post, _ = visible_post(self.repo, self.user, target)
        else:
            msg = self.repo.get(Message, target)
            conversation = (
                self.repo.get(Conversation, msg.conversation_id) if msg else None
            )
            if not conversation or self.user not in (
                conversation.user_low,
                conversation.user_high,
            ):
                raise ApiError("消息不存在", 404)
        self.repo.report(
            submission_id=revision(self.repo, target, post.published_no).id
            if kind == "post"
            else None,
            reporter_id=self.user,
            post_id=target if kind == "post" else None,
            message_id=target if kind == "message" else None,
            reason=string(data, "reason", 300, True),
        )

    def require_admin(self):
        if not is_admin(self.user):
            raise ApiError("需要审核权限", 403)

    def queue(self):
        self.require_admin()
        return self.repo.reports()

    def listings(self, before, pending):
        self.require_admin()
        return self.repo.posts(
            self.user, admin=True, before=before, limit=30, pending=pending
        )

    def users(self, before):
        self.require_admin()
        stmt = (
            select(User.id, Profile.nickname, User.ban_reason, User.account_version)
            .join(Profile, Profile.user_id == User.id)
            .where(User.id < before)
            .order_by(User.id.desc())
            .limit(30)
        )
        return [dict(r) for r in self.repo.session.execute(stmt).mappings()]

    def history(self, before):
        self.require_admin()
        stmt = (
            select(ModerationAction)
            .where(ModerationAction.id < before)
            .order_by(ModerationAction.id.desc())
            .limit(30)
        )
        from ..repositories.base import fields

        return [
            fields(
                x,
                "id",
                "action",
                "reason",
                "post_id",
                "target_user_id",
                "reviewer_id",
                "created_at",
            )
            for x in self.repo.session.scalars(stmt)
        ]

    def account_action(self, key, data):
        self.require_admin()
        user = self.repo.get(User, key, lock=True)
        if not user:
            raise ApiError("账号不存在", 404)
        if key == self.user or is_admin(key):
            raise ApiError("管理员账户受保护", 403)
        if integer(data.get("version")) != user.account_version:
            raise ApiError("账号状态已变更", 409)
        action = choice(data, "decision", ("ban", "unban"))
        reason = string(data, "reason", 300, True)
        if bool(user.ban_reason) == (action == "ban"):
            raise ApiError("账号状态已变更", 409)
        user.ban_reason = reason if action == "ban" else None
        user.account_version += 1
        self.repo.add(
            ModerationAction,
            target_user_id=key,
            reviewer_id=self.user,
            action=action,
            reason=reason,
        )
        notice(
            self.repo,
            key,
            self.user,
            ("账号已封禁。" if action == "ban" else "账号已解封。") + reason,
        )

    def post_action(self, key, data):
        self.require_admin()
        post = self.repo.get(Post, key, lock=True)
        if not post or post.deleted_at:
            raise ApiError("帖子已由作者删除", 409)
        if integer(data.get("version")) != post.decision_version:
            raise ApiError("帖子状态已变更，请刷新", 409)
        action = choice(data, "decision", ("approve", "reject", "close", "restore"))
        reason = string(data, "reason", 300, True)
        draft = revision(self.repo, key, post.submission_no)
        if action in ("approve", "reject"):
            if draft.state not in ("pending", "waiting", "review"):
                raise ApiError("该版本已处理", 409)
            decide_submission(
                self.repo,
                post,
                draft,
                "passed" if action == "approve" else "rejected",
                reason,
                actor=self.user,
            )
        else:
            if post.closed == (action == "close") or (
                action == "restore" and not post.published_no
            ):
                raise ApiError("当前帖子状态无法执行此操作", 409)
            self.set_closed(post, action == "close", reason)
        self.repo.add(
            ModerationAction,
            post_id=key,
            reviewer_id=self.user,
            action=action,
            reason=reason,
        )

    def set_closed(self, post, closed, reason):
        post.closed = closed
        post.decision_version += 1
        label = "已关闭" if closed else "已解除下架"
        notice(
            self.repo,
            post.author_id,
            self.user,
            f"帖子 #{post.id}《{post.title}》{label}。{reason}",
            post.id,
        )

    def review(self, key, data):
        self.require_admin()
        decision = choice(data, "decision", ("dismiss", "hide"))
        report = self.repo.get(Report, key, lock=True)
        if not report or report.decision:
            raise ApiError("举报已处理或不存在", 409)
        reason = string(data, "reason", 300) or (
            "经复核，举报成立" if decision == "hide" else "举报依据不足"
        )
        report.decision, report.reviewer_id, report.reviewed_at = (
            decision,
            self.user,
            now(),
        )
        if decision == "hide":
            if report.post_id:
                post = self.repo.get(Post, report.post_id, lock=True)
                if (
                    not post.closed
                    and not post.deleted_at
                    and report.submission_id
                    and revision(self.repo, post.id, post.published_no).id
                    != report.submission_id
                ):
                    raise ApiError(
                        "公开内容已经更新，请查看当前帖子后直接处理，或驳回本次旧版举报",
                        409,
                    )
                if not post.closed and not post.deleted_at:
                    self.set_closed(post, True, reason)
            else:
                message = self.repo.get(Message, report.message_id, lock=True)
                if not message.hidden_at:
                    message.hidden_at = now()
                    notice(
                        self.repo,
                        message.sender_id,
                        self.user,
                        "被举报的私信已隐藏。" + reason,
                    )
        self.repo.add(
            ModerationAction,
            post_id=report.post_id,
            report_id=key,
            reviewer_id=self.user,
            action=decision,
            reason=reason,
        )
        notice(
            self.repo,
            report.reporter_id,
            self.user,
            f"你的举报 #{key} "
            + ("已处理。" if decision == "hide" else "已驳回。")
            + reason,
        )
