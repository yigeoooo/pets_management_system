ALTER TABLE notifications DROP CONSTRAINT notifications_kind_check;
ALTER TABLE notifications ADD CONSTRAINT notifications_kind_check CHECK (
    kind IN ('comment', 'like', 'friend_request', 'friend_accepted', 'adoption_request', 'adoption_update', 'moderation', 'mention', 'review_request')
);
COMMENT ON COLUMN notifications.kind IS '站内消息类型，review_request 表示管理员待审核提醒，moderation 表示审核结果';

INSERT INTO notifications (recipient_id, actor_id, kind, post_id, detail)
SELECT u.id, p.author_id, 'review_request', p.id, format('提交了《%s》（第 %s 版），请查看审核。', s.title, s.version)
FROM posts p
JOIN post_submissions s ON s.post_id = p.id AND s.version = p.submission_no
CROSS JOIN users u
WHERE u.moderator AND u.ban_reason IS NULL AND p.deleted_at IS NULL
  AND s.state IN ('pending', 'waiting', 'review');
