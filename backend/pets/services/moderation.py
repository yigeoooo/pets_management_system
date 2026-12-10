from sqlalchemy import func, select

from ..database import session
from ..models import (
    Conversation,
    Listing,
    Message,
    ModerationAction,
    Notice,
    Post,
    Profile,
    Report,
    User,
)
from ..repositories.content import ContentRepository
from ..support import ApiError, choice, integer, string
from .common import moderator_ids, now, photos
from .content import visible_post
from .submissions import decide_submission, notice, revision


def is_admin(user):
    return session().scalar(moderator_ids().where(User.id == user)) is not None


class Moderation:
    def __init__(self, repo: ContentRepository, user: int):
        self.repo, self.user = repo, user

    def report(self, data):
        kind = choice(data, "kind", ("post", "message", "user"))
        target = integer(data.get("target_id"))
        reason_codes = data.get("reason_codes", [])
        if not isinstance(reason_codes, list) or len(reason_codes) > 8:
            raise ApiError("举报原因无效")
        if not reason_codes:
            reason_codes = ["其他"]
        reason_codes = list(dict.fromkeys(string({"reason": value}, "reason", 50, True) for value in reason_codes))
        allowed_reasons = {"骚扰或辱骂", "欺诈或虚假信息", "色情低俗", "暴力或危险行为", "侵权或盗用", "垃圾广告", "其他"}
        if not set(reason_codes) <= allowed_reasons:
            raise ApiError("举报原因无效")
        evidence = photos(self.repo, self.user, data, 4)
        if kind == "post":
            post, _ = visible_post(self.repo, self.user, target)
        elif kind == "message":
            msg = self.repo.get(Message, target)
            conversation = (
                self.repo.get(Conversation, msg.conversation_id) if msg else None
            )
            if not conversation or self.user not in (
                conversation.user_low,
                conversation.user_high,
            ):
                raise ApiError("消息不存在", 404)
        elif kind == "user":
            if target == self.user or not self.repo.get(User, target):
                raise ApiError("无法举报该用户", 404)
        report_id = self.repo.report(
            submission_id=revision(self.repo, target, post.published_no).id
            if kind == "post"
            else None,
            reporter_id=self.user,
            post_id=target if kind == "post" else None,
            message_id=target if kind == "message" else None,
            target_user_id=target if kind == "user" else None,
            reason_codes=reason_codes,
            reason=string(data, "reason", 1000),
        )
        if report_id:
            from ..models import ReportMedia
            for position, media_id in enumerate(evidence):
                self.repo.add(ReportMedia, report_id=report_id, position=position, media_id=media_id)
            for recipient in self.repo.session.scalars(moderator_ids()):
                self.repo.add(Notice, recipient_id=recipient, actor_id=self.user,
                    kind="report_request", report_id=report_id,
                    detail=f"收到针对{ {'post':'帖子','message':'私信','user':'用户'}[kind] } #{target} 的举报，请查看并处理。")

    def require_admin(self):
        if not is_admin(self.user):
            raise ApiError("需要审核权限", 403)

    def queue(self):
        self.require_admin()
        return self.repo.reports()

    def listings(self, before, pending, search=""):
        self.require_admin()
        return self.repo.posts(
            self.user, admin=True, before=before, limit=30, pending=pending, search=search
        )

    def detail(self, key):
        self.require_admin()
        rows = self.repo.posts(self.user, key=key, admin=True, limit=1)
        if not rows:
            raise ApiError("帖子不存在", 404)
        return rows[0]

    def pins(self, kind):
        self.require_admin()
        kind = choice({"kind": kind}, "kind", ("share", "adoption"))
        rows = self.repo.session.execute(select(Post.id, Post.title, Post.pin_order)
            .where(Post.kind == kind, Post.pin_order.is_not(None))
            .order_by(Post.pin_order, Post.id))
        return [dict(row) for row in rows.mappings()]

    def pin(self, key, enabled, data):
        self.require_admin()
        kind = self.repo.session.scalar(select(Post.kind).where(Post.id == key))
        if not kind:
            raise ApiError("帖子不存在", 404)
        # Serialize rank assignments and swaps within a board.
        self.repo.session.execute(select(func.pg_advisory_xact_lock(17023, int(kind == "adoption"))))
        post = self.repo.get(Post, key, lock=True)
        if not enabled:
            post.pin_order = None
            return
        listing = self.repo.get(Listing, key) if kind == "adoption" else None
        if post.deleted_at or post.closed or not post.published_no or (listing and listing.status != "open"):
            raise ApiError("只能置顶板块中公开展示的帖子", 409)
        if "order" not in data and post.pin_order is not None:
            return
        highest = self.repo.session.scalar(select(func.max(Post.pin_order)).where(Post.kind == kind)) or 0
        rank = data.get("order", highest + 1)
        if type(rank) is not int or not 1 <= rank <= 2147483647:
            raise ApiError("请输入有效的正整数编号")
        if rank != post.pin_order:
            occupied = self.repo.session.scalar(select(Post).where(Post.kind == kind, Post.pin_order == rank).with_for_update())
            if occupied:
                if post.pin_order is None:
                    raise ApiError("该编号已被占用", 409)
                occupied.pin_order = post.pin_order
            post.pin_order = rank

    def comments(self, key, before):
        self.require_admin()
        if not self.repo.get(Post, key):
            raise ApiError("帖子不存在", 404)
        return self.repo.comments(key, before, 40)

    def users(self, before, query=""):
        self.require_admin()
        stmt = (
            select(User.id, User.account_number, Profile.nickname, User.ban_reason, User.account_version)
            .join(Profile, Profile.user_id == User.id)
            .where(User.id < before)
            .order_by(User.id.desc())
            .limit(30)
        )
        if query:
            condition = Profile.nickname.icontains(query[:100], autoescape=True)
            condition = condition | (User.account_number == query)
            stmt = stmt.where(condition)
        return [dict(r) for r in self.repo.session.execute(stmt).mappings()]

    def user_profile(self, key):
        self.require_admin()
        user = self.repo.get(User, key)
        profile = self.repo.get(Profile, key)
        if not user or not profile:
            raise ApiError("用户不存在", 404)
        return dict(user_id=user.id, account_number=user.account_number, nickname=profile.nickname, city=profile.city,
                    bio=profile.bio, avatar_id=profile.avatar_id, cover_id=profile.cover_id,
                    created_at=user.created_at, ban_reason=user.ban_reason)

    def user_posts(self, key, before):
        self.require_admin()
        return self.repo.posts(self.user, admin=True, author_id=key, before=before, limit=30)

    def user_comments(self, key, before):
        self.require_admin()
        return self.repo.comments(None, before, 30, author_id=key)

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
        if closed:
            post.pin_order = None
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
            elif report.message_id:
                message = self.repo.get(Message, report.message_id, lock=True)
                if not message.hidden_at:
                    message.hidden_at = now()
                    notice(
                        self.repo,
                        message.sender_id,
                        self.user,
                        "被举报的私信已隐藏。" + reason,
                    )
            elif report.target_user_id:
                target = self.repo.get(User, report.target_user_id, lock=True)
                if target.id == self.user or is_admin(target.id):
                    raise ApiError("管理员账号受保护", 403)
                if target and not target.ban_reason:
                    target.ban_reason = reason
                    target.account_version += 1
                    self.repo.add(ModerationAction, target_user_id=target.id,
                        reviewer_id=self.user, action="ban", reason=reason, report_id=key)
                    notice(self.repo, target.id, self.user, "账号因收到的举报已被封禁。" + reason)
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
