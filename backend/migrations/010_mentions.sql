ALTER TABLE notifications
    DROP CONSTRAINT notifications_kind_check,
    DROP CONSTRAINT notifications_check,
    ADD CHECK (kind IN ('mention','moderation') OR ((post_id IS NULL) = (kind IN ('friend_request','friend_accepted')))),
    ADD CONSTRAINT notifications_kind_check CHECK (
        kind IN ('comment','like','friend_request','friend_accepted','adoption_request','adoption_update','moderation','mention')
    ),
    ADD COLUMN message_id bigint REFERENCES messages,
    ADD COLUMN comment_id bigint REFERENCES comments,
    ADD COLUMN conversation_id bigint REFERENCES conversations,
    ADD CONSTRAINT notification_mention_target CHECK (
        kind <> 'mention'
        OR (
            (message_id IS NOT NULL AND comment_id IS NULL AND conversation_id IS NOT NULL AND post_id IS NULL)
            OR (message_id IS NULL AND conversation_id IS NULL AND post_id IS NOT NULL)
        )
    );

COMMENT ON COLUMN notifications.message_id IS '私信@提醒定位到的消息';
COMMENT ON COLUMN notifications.comment_id IS '评论@提醒定位到的评论';
COMMENT ON COLUMN notifications.conversation_id IS '私信@提醒对应的会话';

ALTER TABLE post_submissions ADD COLUMN mention_ids bigint[] NOT NULL DEFAULT '{}';
COMMENT ON COLUMN post_submissions.mention_ids IS '本版正文提及的好友编号，公开时发送提醒';

UPDATE post_submissions SET available_at = now() + interval '5 minutes'
WHERE state = 'waiting' AND available_at > now() + interval '5 minutes';
