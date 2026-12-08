ALTER TABLE posts ADD COLUMN submission_no integer NOT NULL DEFAULT 1,
    ADD COLUMN published_no integer NOT NULL DEFAULT 1,
    ADD COLUMN closed boolean NOT NULL DEFAULT false,
    ADD COLUMN decision_version integer NOT NULL DEFAULT 1;
COMMENT ON COLUMN posts.submission_no IS '作者最近一次提交的版本号';
COMMENT ON COLUMN posts.published_no IS '当前已通过并写入公开正文的版本号，零表示尚未发布';
COMMENT ON COLUMN posts.closed IS '管理员已下架，与作者删除和领养状态独立';
COMMENT ON COLUMN posts.decision_version IS '管理员并发处理及投稿变更的乐观锁版本';
CREATE TABLE post_submissions (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    post_id bigint NOT NULL REFERENCES posts,
    version integer NOT NULL,
    title text NOT NULL, body text NOT NULL, city text NOT NULL, requirements text NOT NULL,
    state text NOT NULL CHECK (state IN ('pending','waiting','review','passed','rejected')),
    reason text NOT NULL DEFAULT '',
    attempts integer NOT NULL DEFAULT 0,
    available_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE(post_id,version)
);
CREATE INDEX submission_jobs ON post_submissions(available_at,id) WHERE state IN ('pending','waiting');
CREATE TABLE submission_media (
    submission_id bigint NOT NULL REFERENCES post_submissions,
    position smallint NOT NULL, media_id uuid NOT NULL REFERENCES media,
    trace_id text UNIQUE, verdict text CHECK (verdict IN ('pass','review','risky')),
    PRIMARY KEY(submission_id,position)
);
INSERT INTO post_submissions(post_id,version,title,body,city,requirements,state)
    SELECT p.id,1,p.title,p.body,coalesce(l.city,''),coalesce(l.requirements,''),'passed' FROM posts p LEFT JOIN adoption_listings l ON l.post_id=p.id;
INSERT INTO submission_media(submission_id,position,media_id)
    SELECT s.id,m.position,m.media_id FROM post_media m JOIN post_submissions s ON s.post_id=m.post_id;
ALTER TABLE reports ADD COLUMN submission_id bigint REFERENCES post_submissions;
COMMENT ON COLUMN reports.submission_id IS '举报时公开的内容版本；历史举报与私信可为空';
CREATE TABLE moderation_actions (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    post_id bigint REFERENCES posts, report_id bigint REFERENCES reports,
    reviewer_id bigint NOT NULL REFERENCES users, action text NOT NULL, reason text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now()
);
ALTER TABLE notifications DROP CONSTRAINT notifications_kind_check, DROP CONSTRAINT notifications_check,
    ADD COLUMN detail text NOT NULL DEFAULT '',
    ADD CHECK(kind IN ('comment','friend_request','friend_accepted','adoption_request','adoption_update','moderation')),
    ADD CHECK(kind='moderation' OR ((post_id IS NULL) = (kind IN ('friend_request','friend_accepted'))));
COMMENT ON COLUMN notifications.detail IS '独立可读的站内审核结果、帖子编号及原因';
COMMENT ON TABLE post_submissions IS '送审文本版本与检测任务';
COMMENT ON COLUMN post_submissions.id IS '送审编号';
COMMENT ON COLUMN post_submissions.post_id IS '所属帖子';
COMMENT ON COLUMN post_submissions.version IS '该帖子内版本号';
COMMENT ON COLUMN post_submissions.title IS '本版标题';
COMMENT ON COLUMN post_submissions.body IS '本版正文';
COMMENT ON COLUMN post_submissions.city IS '本版领养城市';
COMMENT ON COLUMN post_submissions.requirements IS '本版领养要求';
COMMENT ON COLUMN post_submissions.state IS '待检测、等图片、人工复核、通过或退回';
COMMENT ON COLUMN post_submissions.reason IS '审核说明';
COMMENT ON COLUMN post_submissions.attempts IS '领取次数';
COMMENT ON COLUMN post_submissions.available_at IS '下次执行时间或任务租约期限';
COMMENT ON TABLE submission_media IS '版本图片及微信异步检测结果';
COMMENT ON COLUMN submission_media.submission_id IS '所属送审版本';
COMMENT ON COLUMN submission_media.position IS '展示顺序';
COMMENT ON COLUMN submission_media.media_id IS '私有图片编号';
COMMENT ON COLUMN submission_media.trace_id IS '微信检测任务标识';
COMMENT ON COLUMN submission_media.verdict IS '微信返回的判定';
COMMENT ON TABLE moderation_actions IS '管理员操作历史';
COMMENT ON COLUMN moderation_actions.id IS '操作记录编号';
COMMENT ON COLUMN moderation_actions.post_id IS '关联帖子';
COMMENT ON COLUMN moderation_actions.report_id IS '关联举报';
COMMENT ON COLUMN moderation_actions.reviewer_id IS '实际操作者';
COMMENT ON COLUMN moderation_actions.action IS '审核动作';
COMMENT ON COLUMN moderation_actions.reason IS '操作原因';
COMMENT ON COLUMN moderation_actions.created_at IS '操作时间';
ALTER TABLE users ADD COLUMN moderator boolean NOT NULL DEFAULT false,
    ADD COLUMN ban_reason text, ADD COLUMN account_version integer NOT NULL DEFAULT 1;
COMMENT ON COLUMN users.moderator IS '由服务器操作员授予的管理员身份';
COMMENT ON COLUMN users.ban_reason IS '当前账号封禁原因，空表示可用';
COMMENT ON COLUMN users.account_version IS '并发封禁操作的版本号';
ALTER TABLE moderation_actions ADD COLUMN target_user_id bigint REFERENCES users;
COMMENT ON COLUMN moderation_actions.target_user_id IS '封禁或解封操作针对的用户';
DROP INDEX one_post_report;
CREATE UNIQUE INDEX one_version_report ON reports(reporter_id,submission_id) WHERE submission_id IS NOT NULL;
CREATE UNIQUE INDEX one_legacy_post_report ON reports(reporter_id,post_id) WHERE submission_id IS NULL AND post_id IS NOT NULL;
