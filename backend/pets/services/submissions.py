from sqlalchemy import select

from ..models import Friendship, Listing, Notice, PostPhoto, Submission, SubmissionMedia
from .common import moderator_ids, now, notify


def revision(repo, post_id, number):
    return repo.session.scalar(
        select(Submission).where(
            Submission.post_id == post_id, Submission.version == number
        )
    )


def attachments(repo, submission_id):
    return list(
        repo.session.scalars(
            select(SubmissionMedia)
            .where(SubmissionMedia.submission_id == submission_id)
            .order_by(SubmissionMedia.position)
        )
    )


def notice(repo, recipient, actor, detail, post_id=None):
    repo.add(
        Notice,
        recipient_id=recipient,
        actor_id=actor,
        kind="moderation",
        post_id=post_id,
        detail=detail,
    )


def decide_submission(repo, post, draft, state, reason, *, actor=None, announce=True):
    if draft.version != post.submission_no or post.deleted_at:
        return
    draft.state, draft.reason = state, reason
    post.decision_version += 1
    if state == "passed":
        post.title, post.body = draft.title, draft.body
        post.location_name = draft.location_name
        post.location_city = draft.location_city
        listing = repo.get(Listing, post.id)
        if listing:
            listing.city, listing.requirements = draft.city, draft.requirements
        repo.replace_photos(
            PostPhoto,
            PostPhoto.post_id,
            post.id,
            [item.media_id for item in attachments(repo, draft.id)],
        )
        previous = revision(repo, post.id, post.published_no) if post.published_no else None
        existing = previous.mention_ids if previous else []
        if not post.closed and (not listing or listing.status != "withdrawn"):
            for peer in set(draft.mention_ids) - set(existing):
                relation = repo.get(Friendship, tuple(sorted((peer, post.author_id))))
                if relation and relation.status == "accepted":
                    notify(repo, post.author_id, peer, "mention", post.id)
        post.published_no = draft.version
    if announce and state in ("passed", "rejected"):
        label = (
            "审核通过，仍处于下架状态"
            if state == "passed" and post.closed
            else {"passed": "审核通过", "rejected": "审核退回"}[state]
        )
        notice(
            repo,
            post.author_id,
            actor or post.author_id,
            f"《{draft.title}》{label}。{reason}",
            post.id,
        )


def submit(repo, post, title, body, city, requirements, images, local_demo, location="", mentioned=(), location_city=""):
    post.submission_no += 1
    post.decision_version += 1
    draft = repo.add(
        Submission,
        post_id=post.id,
        version=post.submission_no,
        title=title,
        body=body,
        city=city,
        requirements=requirements,
        location_name=location,
        location_city=location_city,
        mention_ids=list(mentioned),
        state="pending",
        available_at=now(),
    )
    for i, media_id in enumerate(images):
        repo.add(SubmissionMedia, submission_id=draft.id, position=i, media_id=media_id)
    if local_demo:
        decide_submission(repo, post, draft, "passed", "本地模拟检测", announce=False)
    else:
        for recipient in repo.session.scalars(moderator_ids()):
            repo.add(Notice, recipient_id=recipient, actor_id=post.author_id,
                     post_id=post.id, kind="review_request",
                     detail=f"提交了《{title}》（第 {draft.version} 版），请查看审核。")
