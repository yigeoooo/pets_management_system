"""Run with APP_ENV=dev uv run python -m pets.moderation_worker."""

import logging
import time
from datetime import timedelta

from flask import current_app
from sqlalchemy import select

from . import create_app
from .database import session
from .models import Post, Submission, SubmissionMedia, User
from .repositories.content import ContentRepository
from .services import wechat_security as wx
from .services.common import now
from .services.submissions import attachments, decide_submission
from .support import media_signer

logger = logging.getLogger("pets.moderation")


def apply_results(repo, post, draft, verdicts):
    if "risky" in verdicts:
        decide_submission(
            repo, post, draft, "rejected", "微信内容检测提示违规，请修改后重提"
        )
    elif "review" in verdicts:
        decide_submission(repo, post, draft, "review", "微信建议人工复核")
    elif all(v == "pass" for v in verdicts):
        decide_submission(repo, post, draft, "passed", "内容检测通过")


def receive_result(trace, result):
    repo = ContentRepository(session())
    item = repo.session.scalar(
        select(SubmissionMedia).where(SubmissionMedia.trace_id == trace)
    )
    if not item:
        return False
    draft = repo.get(Submission, item.submission_id)
    post = repo.get(Post, draft.post_id, lock=True)
    repo.refresh(draft)
    repo.refresh(item)
    if (
        draft.state not in ("pending", "waiting")
        or draft.version != post.submission_no
        or post.deleted_at
        or item.verdict
    ):
        return True
    item.verdict = result
    apply_results(repo, post, draft, [x.verdict for x in attachments(repo, draft.id)])
    return True


def run_one():
    repo = ContentRepository(session())
    db = repo.session
    draft = db.scalar(
        select(Submission)
        .join(Post, Post.id == Submission.post_id)
        .where(
            Submission.state.in_(("pending", "waiting")),
            Submission.available_at <= now(),
            Submission.version == Post.submission_no,
            Post.deleted_at.is_(None),
        )
        .order_by(Submission.available_at, Submission.id)
        .limit(1)
        .with_for_update(of=Submission, skip_locked=True)
    )
    if not draft:
        db.rollback()
        return False
    if draft.state == "waiting" or draft.attempts >= 3:
        key = draft.id
        draft.state, draft.reason = "review", "微信检测超时，请人工复核"
        db.commit()
        logger.warning("submission=%s state=review reason=timeout", key)
        return True
    draft.attempts += 1
    draft.available_at = now() + timedelta(minutes=3)
    key, post_id, attempt = draft.id, draft.post_id, draft.attempts
    openid = repo.get(User, repo.get(Post, post_id).author_id).openid
    parts = [s for s in (draft.title, draft.body, draft.city, draft.requirements) if s]
    media = [(x.position, str(x.media_id), x.trace_id) for x in attachments(repo, key)]
    db.commit()  # Do not hold a pooled connection across provider calls.
    logger.info("submission=%s post=%s attempt=%s processing", key, post_id, attempt)
    try:
        # Each field is within the provider's text length limit.
        checks = [wx.check_text(openid, text) for text in parts]
        traces = {}
        if all(v == "pass" for v in checks) and media:
            origin = current_app.config.get("PUBLIC_API_ORIGIN", "").rstrip("/")
            if not origin.startswith("https://"):
                raise wx.ProviderError("图片检测需要公网 HTTPS 地址")
            for pos, media_id, previous in media:
                if not previous:
                    url = (
                        origin
                        + "/api/media/"
                        + media_signer().dumps({"media": media_id, "scan": key})
                    )
                    traces[pos] = wx.check_image(openid, url)
    except wx.ProviderError as exc:
        post = repo.get(Post, post_id, lock=True)
        draft = repo.get(Submission, key, lock=True)
        if (
            draft.state == "pending"
            and draft.attempts == attempt
            and draft.version == post.submission_no
        ):
            draft.reason = str(exc)
            draft.available_at = now() + timedelta(seconds=15 * attempt)
            if attempt >= 3:
                draft.state = "review"
        state = draft.state
        db.commit()
        logger.warning(
            "submission=%s attempt=%s state=%s provider_error=%s",
            key,
            attempt,
            state,
            exc,
        )
        return True
    post = repo.get(Post, post_id, lock=True)
    draft = repo.get(Submission, key, lock=True)
    if (
        draft.state == "pending"
        and draft.attempts == attempt
        and draft.version == post.submission_no
        and not post.deleted_at
    ):
        for pos, trace in traces.items():
            repo.get(SubmissionMedia, (key, pos)).trace_id = trace
        if media and all(v == "pass" for v in checks):
            draft.state, draft.available_at = "waiting", now() + timedelta(minutes=30)
        else:
            apply_results(repo, post, draft, checks)
    state = draft.state
    db.commit()
    logger.info("submission=%s attempt=%s state=%s", key, attempt, state)
    return True


if __name__ == "__main__":
    app = create_app()
    logger.info("moderation worker ready environment=%s", app.config["APP_ENV"])
    while True:
        with app.app_context():
            worked = run_one()
        if not worked:
            time.sleep(2)
