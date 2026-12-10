ALTER TABLE reports
    ADD COLUMN target_user_id bigint REFERENCES users,
    ADD COLUMN reason_codes text[] NOT NULL DEFAULT '{}';

ALTER TABLE reports DROP CONSTRAINT reports_check;
ALTER TABLE reports ADD CONSTRAINT reports_one_target
    CHECK (num_nonnulls(post_id, message_id, target_user_id) = 1);
CREATE UNIQUE INDEX one_user_report ON reports(reporter_id, target_user_id)
    WHERE target_user_id IS NOT NULL;

CREATE TABLE report_media (
    report_id bigint NOT NULL REFERENCES reports,
    position smallint NOT NULL,
    media_id uuid NOT NULL REFERENCES media,
    PRIMARY KEY (report_id, position),
    UNIQUE (report_id, media_id)
);
COMMENT ON TABLE report_media IS '举报附带的证据截图';
COMMENT ON COLUMN report_media.report_id IS '对应举报';
COMMENT ON COLUMN report_media.position IS '截图显示顺序';
COMMENT ON COLUMN report_media.media_id IS '举报人上传的证据图片';
COMMENT ON COLUMN reports.target_user_id IS '被举报的用户，与帖子或消息二选一';
COMMENT ON COLUMN reports.reason_codes IS '举报人选择的原因';

ALTER TABLE notifications ADD COLUMN report_id bigint REFERENCES reports;
DO $$
DECLARE constraint_name text;
BEGIN
    FOR constraint_name IN
        SELECT conname FROM pg_constraint
        WHERE conrelid = 'notifications'::regclass AND contype = 'c'
    LOOP
        EXECUTE format('ALTER TABLE notifications DROP CONSTRAINT %I', constraint_name);
    END LOOP;
END $$;
ALTER TABLE notifications ALTER COLUMN kind DROP DEFAULT;
ALTER TABLE notifications ADD CONSTRAINT notifications_kind_check
    CHECK (kind IN ('comment','like','friend_request','friend_accepted','adoption_request','adoption_update','moderation','mention','review_request','report_request'));
ALTER TABLE notifications ADD CONSTRAINT notifications_post_kind_check
    CHECK (kind IN ('moderation','mention','report_request') OR ((post_id IS NULL) = (kind IN ('friend_request','friend_accepted'))));
ALTER TABLE notifications ADD CONSTRAINT notifications_mention_check
    CHECK (kind <> 'mention' OR ((message_id IS NOT NULL AND comment_id IS NULL AND conversation_id IS NOT NULL AND post_id IS NULL) OR (message_id IS NULL AND conversation_id IS NULL AND post_id IS NOT NULL)));
ALTER TABLE notifications ADD CONSTRAINT notifications_report_check
    CHECK (kind <> 'report_request' OR report_id IS NOT NULL);
COMMENT ON COLUMN notifications.report_id IS '管理员举报提醒所关联的举报';
