-- 毛茸邻里 PostgreSQL 初始化脚本。在已创建的项目数据库内执行整个文件。
-- 由 backend/migrations 生成；已有数据保留，校验失败时整次执行回滚。
BEGIN;
SET LOCAL search_path = public;
SELECT pg_advisory_xact_lock(571032303);
CREATE TABLE IF NOT EXISTS schema_migrations (
    name text PRIMARY KEY,
    checksum text NOT NULL,
    applied_at timestamptz NOT NULL DEFAULT now()
);

-- 001_initial.sql
DO $pet_migration$
BEGIN
    IF EXISTS (SELECT FROM schema_migrations WHERE name = '001_initial.sql' AND checksum <> 'b69317177feb1f428d119968abd9444611c4400929894ca54a892edd3da22d54') THEN
        RAISE EXCEPTION 'Migration checksum mismatch: 001_initial.sql';
    END IF;
    IF NOT EXISTS (SELECT FROM schema_migrations WHERE name = '001_initial.sql') THEN
CREATE TABLE users (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    openid text NOT NULL UNIQUE,
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE sessions (
    token_hash bytea PRIMARY KEY,
    user_id bigint NOT NULL REFERENCES users,
    expires_at timestamptz NOT NULL
);
CREATE INDEX sessions_expiration ON sessions (expires_at);

CREATE TABLE media (
    id uuid PRIMARY KEY,
    uploader_id bigint NOT NULL REFERENCES users,
    content_type text NOT NULL CHECK (content_type IN ('image/jpeg', 'image/png')),
    byte_size integer NOT NULL CHECK (byte_size > 0),
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE profiles (
    user_id bigint PRIMARY KEY REFERENCES users,
    nickname text NOT NULL CHECK (char_length(nickname) BETWEEN 1 AND 30),
    avatar_id uuid REFERENCES media,
    bio text NOT NULL DEFAULT '',
    city text NOT NULL DEFAULT '',
    accepts_strangers boolean NOT NULL DEFAULT true
);

CREATE TABLE pet_species (
    code text PRIMARY KEY,
    label text NOT NULL UNIQUE
);

INSERT INTO pet_species (code, label) VALUES
    ('dog', '狗'), ('cat', '猫'), ('rabbit', '兔子'), ('bird', '鸟'),
    ('rodent', '啮齿类'), ('reptile', '爬宠'), ('fish', '鱼'), ('other', '其他');

CREATE TABLE pets (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name text NOT NULL,
    species_code text NOT NULL REFERENCES pet_species,
    breed text NOT NULL DEFAULT '',
    sex text NOT NULL CHECK (sex IN ('male', 'female', 'unknown')),
    birth_date date,
    description text NOT NULL DEFAULT '',
    archived_at timestamptz
);

CREATE TABLE pet_ownerships (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    pet_id bigint NOT NULL REFERENCES pets,
    user_id bigint NOT NULL REFERENCES users,
    started_at timestamptz NOT NULL DEFAULT now(),
    ended_at timestamptz,
    CHECK (ended_at IS NULL OR ended_at >= started_at)
);
CREATE UNIQUE INDEX pet_current_owner ON pet_ownerships(pet_id) WHERE ended_at IS NULL;
CREATE INDEX user_current_pets ON pet_ownerships(user_id, pet_id) WHERE ended_at IS NULL;

CREATE TABLE pet_media (
    pet_id bigint NOT NULL REFERENCES pets,
    position smallint NOT NULL,
    media_id uuid NOT NULL REFERENCES media,
    PRIMARY KEY (pet_id, position),
    UNIQUE (pet_id, media_id)
);

CREATE TABLE posts (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    author_id bigint NOT NULL REFERENCES users,
    kind text NOT NULL CHECK (kind IN ('share', 'adoption')),
    title text NOT NULL,
    body text NOT NULL DEFAULT '',
    created_at timestamptz NOT NULL DEFAULT now(),
    deleted_at timestamptz
);
CREATE INDEX posts_feed ON posts(kind, id DESC) WHERE deleted_at IS NULL;
CREATE INDEX posts_author ON posts(author_id, id DESC) WHERE deleted_at IS NULL;

CREATE TABLE share_pets (
    post_id bigint PRIMARY KEY REFERENCES posts,
    pet_id bigint NOT NULL REFERENCES pets
);

CREATE TABLE post_media (
    post_id bigint NOT NULL REFERENCES posts,
    position smallint NOT NULL,
    media_id uuid NOT NULL REFERENCES media,
    PRIMARY KEY (post_id, position),
    UNIQUE (post_id, media_id)
);

CREATE TABLE comments (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    post_id bigint NOT NULL REFERENCES posts,
    author_id bigint NOT NULL REFERENCES users,
    parent_id bigint,
    body text NOT NULL DEFAULT '',
    created_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (post_id, id),
    FOREIGN KEY (post_id, parent_id) REFERENCES comments (post_id, id)
);

CREATE TABLE comment_media (
    comment_id bigint NOT NULL REFERENCES comments,
    position smallint NOT NULL,
    media_id uuid NOT NULL REFERENCES media,
    PRIMARY KEY (comment_id, position),
    UNIQUE (comment_id, media_id)
);

CREATE TABLE post_likes (
    post_id bigint NOT NULL REFERENCES posts,
    user_id bigint NOT NULL REFERENCES users,
    PRIMARY KEY (post_id, user_id)
);

CREATE TABLE adoption_listings (
    post_id bigint PRIMARY KEY REFERENCES posts,
    pet_id bigint NOT NULL REFERENCES pets,
    city text NOT NULL,
    requirements text NOT NULL,
    status text NOT NULL DEFAULT 'open'
        CHECK (status IN ('open', 'in_progress', 'completed', 'cancelled'))
);
CREATE UNIQUE INDEX one_open_listing_per_pet ON adoption_listings(pet_id)
    WHERE status IN ('open', 'in_progress');

CREATE TABLE adoption_applications (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    post_id bigint NOT NULL REFERENCES adoption_listings,
    applicant_id bigint NOT NULL REFERENCES users,
    introduction text NOT NULL,
    status text NOT NULL DEFAULT 'pending'
        CHECK (status IN ('pending', 'accepted', 'rejected', 'withdrawn', 'completed')),
    created_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (post_id, applicant_id)
);
CREATE UNIQUE INDEX one_selected_application_per_listing ON adoption_applications(post_id)
    WHERE status IN ('accepted', 'completed');
CREATE INDEX applicant_history ON adoption_applications(applicant_id, id DESC);

CREATE TABLE friendships (
    user_low bigint NOT NULL REFERENCES users,
    user_high bigint NOT NULL REFERENCES users,
    requester_id bigint NOT NULL REFERENCES users,
    status text NOT NULL CHECK (status IN ('pending', 'accepted', 'declined', 'removed')),
    updated_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (user_low, user_high),
    CHECK (user_low < user_high AND requester_id IN (user_low, user_high))
);
CREATE INDEX friendships_other_user ON friendships(user_high, user_low);

CREATE TABLE user_blocks (
    blocker_id bigint NOT NULL REFERENCES users,
    blocked_id bigint NOT NULL REFERENCES users,
    PRIMARY KEY (blocker_id, blocked_id),
    CHECK (blocker_id <> blocked_id)
);

CREATE TABLE conversations (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    user_low bigint NOT NULL REFERENCES users,
    user_high bigint NOT NULL REFERENCES users,
    initiator_id bigint NOT NULL REFERENCES users,
    status text NOT NULL CHECK (status IN ('pending', 'accepted', 'declined')),
    UNIQUE (user_low, user_high),
    CHECK (user_low < user_high AND initiator_id IN (user_low, user_high))
);
CREATE INDEX conversations_other_user ON conversations(user_high, user_low);

CREATE TABLE messages (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    conversation_id bigint NOT NULL REFERENCES conversations,
    sender_id bigint NOT NULL REFERENCES users,
    client_id uuid NOT NULL,
    body text NOT NULL DEFAULT '',
    created_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (conversation_id, id),
    UNIQUE (conversation_id, sender_id, client_id)
);

CREATE TABLE message_media (
    message_id bigint NOT NULL REFERENCES messages,
    position smallint NOT NULL,
    media_id uuid NOT NULL REFERENCES media,
    PRIMARY KEY (message_id, position),
    UNIQUE (message_id, media_id)
);

CREATE TABLE conversation_reads (
    conversation_id bigint NOT NULL REFERENCES conversations,
    user_id bigint NOT NULL REFERENCES users,
    last_message_id bigint NOT NULL,
    PRIMARY KEY (conversation_id, user_id),
    FOREIGN KEY (conversation_id, last_message_id) REFERENCES messages (conversation_id, id)
);

CREATE TABLE notifications (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    recipient_id bigint NOT NULL REFERENCES users,
    actor_id bigint NOT NULL REFERENCES users,
    kind text NOT NULL CHECK (kind IN ('comment', 'friend_request', 'friend_accepted', 'adoption_request', 'adoption_update')),
    post_id bigint REFERENCES posts,
    created_at timestamptz NOT NULL DEFAULT now(),
    read_at timestamptz,
    CHECK ((post_id IS NULL) = (kind IN ('friend_request', 'friend_accepted')))
);
CREATE INDEX notification_inbox ON notifications (recipient_id, id DESC);

        INSERT INTO schema_migrations(name, checksum) VALUES ('001_initial.sql', 'b69317177feb1f428d119968abd9444611c4400929894ca54a892edd3da22d54');
    END IF;
END
$pet_migration$;

-- 002_simple_adoption.sql
DO $pet_migration$
BEGIN
    IF EXISTS (SELECT FROM schema_migrations WHERE name = '002_simple_adoption.sql' AND checksum <> '65defcc5d89887caccbb58dae8419e0e05fb39ca41415a92192ec2032bc5037d') THEN
        RAISE EXCEPTION 'Migration checksum mismatch: 002_simple_adoption.sql';
    END IF;
    IF NOT EXISTS (SELECT FROM schema_migrations WHERE name = '002_simple_adoption.sql') THEN
-- 保留原迁移的校验和与曾经提交的申请记录。
ALTER TABLE adoption_applications RENAME TO legacy_adoption_applications;
DROP INDEX one_open_listing_per_pet;
ALTER TABLE adoption_listings DROP CONSTRAINT adoption_listings_status_check;
UPDATE adoption_listings SET status = CASE status
    WHEN 'completed' THEN 'adopted' WHEN 'cancelled' THEN 'withdrawn' ELSE 'open' END;
ALTER TABLE adoption_listings ADD CHECK (status IN ('open','adopted','withdrawn'));
ALTER TABLE adoption_listings ALTER COLUMN pet_id DROP NOT NULL;
ALTER TABLE adoption_listings ADD COLUMN version integer NOT NULL DEFAULT 1;
ALTER TABLE adoption_listings ADD COLUMN updated_at timestamptz NOT NULL DEFAULT now();
CREATE UNIQUE INDEX one_open_listing_per_pet ON adoption_listings(pet_id) WHERE status='open';
ALTER TABLE comments ADD COLUMN deleted_at timestamptz;
ALTER TABLE messages ADD COLUMN post_id bigint REFERENCES posts;
ALTER TABLE messages ADD COLUMN hidden_at timestamptz;
ALTER TABLE conversations ADD COLUMN request_after_id bigint NOT NULL DEFAULT 0;
CREATE TABLE reports (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    reporter_id bigint NOT NULL REFERENCES users,
    post_id bigint REFERENCES posts,
    message_id bigint REFERENCES messages,
    reason text NOT NULL,
    decision text CHECK (decision IN ('dismiss','hide')),
    reviewer_id bigint REFERENCES users,
    created_at timestamptz NOT NULL DEFAULT now(),
    reviewed_at timestamptz,
    CHECK (num_nonnulls(post_id,message_id)=1)
);
CREATE UNIQUE INDEX one_post_report ON reports(reporter_id,post_id);
CREATE UNIQUE INDEX one_message_report ON reports(reporter_id,message_id);
ALTER TABLE conversations DROP CONSTRAINT conversations_status_check;
ALTER TABLE conversations ADD CHECK (status IN ('new','pending','accepted','declined'));

        INSERT INTO schema_migrations(name, checksum) VALUES ('002_simple_adoption.sql', '65defcc5d89887caccbb58dae8419e0e05fb39ca41415a92192ec2032bc5037d');
    END IF;
END
$pet_migration$;

-- 003_dictionary.sql
DO $pet_migration$
BEGIN
    IF EXISTS (SELECT FROM schema_migrations WHERE name = '003_dictionary.sql' AND checksum <> 'e2be0f17b505309e709414903b91851b843c733cf1eb4d066ae78c0930280823') THEN
        RAISE EXCEPTION 'Migration checksum mismatch: 003_dictionary.sql';
    END IF;
    IF NOT EXISTS (SELECT FROM schema_migrations WHERE name = '003_dictionary.sql') THEN
COMMENT ON TABLE schema_migrations IS '数据库迁移执行记录';
COMMENT ON COLUMN schema_migrations.name IS '迁移文件名';
COMMENT ON COLUMN schema_migrations.checksum IS '文件内容的SHA256校验值';
COMMENT ON COLUMN schema_migrations.applied_at IS '成功执行时间';

COMMENT ON TABLE users IS '微信登录账号';
COMMENT ON COLUMN users.id IS '用户编号';
COMMENT ON COLUMN users.openid IS '当前小程序内的微信用户标识';
COMMENT ON COLUMN users.created_at IS '首次登录时间';

COMMENT ON TABLE sessions IS '服务端登录会话，退出时物理删除';
COMMENT ON COLUMN sessions.token_hash IS '会话令牌的摘要';
COMMENT ON COLUMN sessions.user_id IS '登录用户';
COMMENT ON COLUMN sessions.expires_at IS '失效时间';

COMMENT ON TABLE media IS '私有桶图片元数据';
COMMENT ON COLUMN media.id IS '图片编号，同时为桶内对象键';
COMMENT ON COLUMN media.uploader_id IS '上传用户';
COMMENT ON COLUMN media.content_type IS '处理后的图片格式';
COMMENT ON COLUMN media.byte_size IS '写入桶的字节数';
COMMENT ON COLUMN media.created_at IS '上传时间';

COMMENT ON TABLE profiles IS '用户可编辑资料与消息偏好';
COMMENT ON COLUMN profiles.user_id IS '所属账号';
COMMENT ON COLUMN profiles.nickname IS '展示昵称';
COMMENT ON COLUMN profiles.avatar_id IS '头像图片，空值表示默认头像';
COMMENT ON COLUMN profiles.bio IS '个人简介';
COMMENT ON COLUMN profiles.city IS '公开展示城市';
COMMENT ON COLUMN profiles.accepts_strangers IS '是否允许陌生人发送首次咨询';

COMMENT ON TABLE pet_species IS '宠物种类字典';
COMMENT ON COLUMN pet_species.code IS '稳定的种类代码';
COMMENT ON COLUMN pet_species.label IS '中文显示名';

COMMENT ON TABLE pets IS '宠物档案，归档保留历史帖子关联';
COMMENT ON COLUMN pets.id IS '宠物编号';
COMMENT ON COLUMN pets.name IS '宠物名字';
COMMENT ON COLUMN pets.species_code IS '所属种类';
COMMENT ON COLUMN pets.breed IS '主人填写的品种描述';
COMMENT ON COLUMN pets.sex IS 'male公、female母、unknown未知';
COMMENT ON COLUMN pets.birth_date IS '出生日期，可留空';
COMMENT ON COLUMN pets.description IS '性格和其他介绍';
COMMENT ON COLUMN pets.archived_at IS '归档时间，空值表示使用中';

COMMENT ON TABLE pet_ownerships IS '宠物档案的管理人及历史';
COMMENT ON COLUMN pet_ownerships.id IS '持有记录编号';
COMMENT ON COLUMN pet_ownerships.pet_id IS '所属宠物';
COMMENT ON COLUMN pet_ownerships.user_id IS '持有人';
COMMENT ON COLUMN pet_ownerships.started_at IS '起始时间';
COMMENT ON COLUMN pet_ownerships.ended_at IS '结束时间，空值表示当前持有人';

COMMENT ON TABLE pet_media IS '宠物相册图片及显示顺序';
COMMENT ON COLUMN pet_media.pet_id IS '宠物档案';
COMMENT ON COLUMN pet_media.position IS '从零开始的顺序';
COMMENT ON COLUMN pet_media.media_id IS '图片编号';

COMMENT ON TABLE posts IS '社区动态公共内容，删除后隐藏';
COMMENT ON COLUMN posts.id IS '帖子编号';
COMMENT ON COLUMN posts.author_id IS '发布用户';
COMMENT ON COLUMN posts.kind IS 'share生活或adoption领养';
COMMENT ON COLUMN posts.title IS '标题';
COMMENT ON COLUMN posts.body IS '正文';
COMMENT ON COLUMN posts.created_at IS '发布时间';
COMMENT ON COLUMN posts.deleted_at IS '删除或审核隐藏时间，空值表示正常';

COMMENT ON TABLE share_pets IS '分享帖关联的宠物档案';
COMMENT ON COLUMN share_pets.post_id IS '分享帖编号';
COMMENT ON COLUMN share_pets.pet_id IS '关联的宠物';

COMMENT ON TABLE post_media IS '帖子配图及显示顺序';
COMMENT ON COLUMN post_media.post_id IS '所属帖子';
COMMENT ON COLUMN post_media.position IS '从零开始的顺序';
COMMENT ON COLUMN post_media.media_id IS '图片编号';

COMMENT ON TABLE comments IS '帖子评论及回复，删除保留回复位置';
COMMENT ON COLUMN comments.id IS '评论编号';
COMMENT ON COLUMN comments.post_id IS '所属帖子';
COMMENT ON COLUMN comments.author_id IS '评论者';
COMMENT ON COLUMN comments.parent_id IS '同帖父评论，空值为直接评论';
COMMENT ON COLUMN comments.body IS '评论正文，支持表情';
COMMENT ON COLUMN comments.created_at IS '发表时间';
COMMENT ON COLUMN comments.deleted_at IS '删除时间，空值表示可见';

COMMENT ON TABLE comment_media IS '评论配图';
COMMENT ON COLUMN comment_media.comment_id IS '所属评论';
COMMENT ON COLUMN comment_media.position IS '从零开始的顺序';
COMMENT ON COLUMN comment_media.media_id IS '图片编号';

COMMENT ON TABLE post_likes IS '用户对帖子的点赞，取消时移除关系';
COMMENT ON COLUMN post_likes.post_id IS '帖子编号';
COMMENT ON COLUMN post_likes.user_id IS '点赞用户';

COMMENT ON TABLE adoption_listings IS '领养帖的咨询条件与展示状态';
COMMENT ON COLUMN adoption_listings.post_id IS '领养帖编号';
COMMENT ON COLUMN adoption_listings.pet_id IS '关联宠物，可为空';
COMMENT ON COLUMN adoption_listings.city IS '交接城市';
COMMENT ON COLUMN adoption_listings.requirements IS '领养条件';
COMMENT ON COLUMN adoption_listings.status IS 'open待领养、adopted已领养、withdrawn已撤下';
COMMENT ON COLUMN adoption_listings.version IS '状态并发更新版本';
COMMENT ON COLUMN adoption_listings.updated_at IS '最近一次状态更新时间';

COMMENT ON TABLE legacy_adoption_applications IS '旧版领养申请存档，仅保留历史';
COMMENT ON COLUMN legacy_adoption_applications.id IS '旧申请编号';
COMMENT ON COLUMN legacy_adoption_applications.post_id IS '领养帖编号';
COMMENT ON COLUMN legacy_adoption_applications.applicant_id IS '申请用户';
COMMENT ON COLUMN legacy_adoption_applications.introduction IS '申请说明';
COMMENT ON COLUMN legacy_adoption_applications.status IS '旧流程中的申请状态';
COMMENT ON COLUMN legacy_adoption_applications.created_at IS '申请时间';

COMMENT ON TABLE friendships IS '每对用户唯一的好友关系';
COMMENT ON COLUMN friendships.user_low IS '编号较小的一方';
COMMENT ON COLUMN friendships.user_high IS '编号较大的一方';
COMMENT ON COLUMN friendships.requester_id IS '申请发起人';
COMMENT ON COLUMN friendships.status IS 'pending待处理、accepted好友、declined已拒绝、removed已解除';
COMMENT ON COLUMN friendships.updated_at IS '关系变更时间';

COMMENT ON TABLE user_blocks IS '单向屏蔽，解除时移除此关系';
COMMENT ON COLUMN user_blocks.blocker_id IS '执行屏蔽的用户';
COMMENT ON COLUMN user_blocks.blocked_id IS '被屏蔽用户';

COMMENT ON TABLE conversations IS '一对一私信会话和消息请求状态';
COMMENT ON COLUMN conversations.id IS '会话编号';
COMMENT ON COLUMN conversations.user_low IS '编号较小的一方';
COMMENT ON COLUMN conversations.user_high IS '编号较大的一方';
COMMENT ON COLUMN conversations.initiator_id IS '本轮请求发起方';
COMMENT ON COLUMN conversations.status IS 'new待重新联系、pending待接受、accepted可聊天、declined已拒绝';
COMMENT ON COLUMN conversations.request_after_id IS '本轮陌生人请求之前的最后消息编号';

COMMENT ON TABLE messages IS '用户私信与可选领养帖引用';
COMMENT ON COLUMN messages.id IS '服务端消息编号';
COMMENT ON COLUMN messages.conversation_id IS '所属会话';
COMMENT ON COLUMN messages.sender_id IS '发送用户';
COMMENT ON COLUMN messages.client_id IS '客户端生成的重试去重标识';
COMMENT ON COLUMN messages.body IS '消息正文';
COMMENT ON COLUMN messages.created_at IS '发送时间';
COMMENT ON COLUMN messages.post_id IS '咨询的领养帖，可为空';
COMMENT ON COLUMN messages.hidden_at IS '审核隐藏时间';

COMMENT ON TABLE message_media IS '消息附带图片';
COMMENT ON COLUMN message_media.message_id IS '所属消息';
COMMENT ON COLUMN message_media.position IS '从零开始的顺序';
COMMENT ON COLUMN message_media.media_id IS '图片编号';

COMMENT ON TABLE conversation_reads IS '每个会话参与者的已读游标';
COMMENT ON COLUMN conversation_reads.conversation_id IS '所属会话';
COMMENT ON COLUMN conversation_reads.user_id IS '阅读者';
COMMENT ON COLUMN conversation_reads.last_message_id IS '已读的最大消息编号';

COMMENT ON TABLE notifications IS '用户站内提醒';
COMMENT ON COLUMN notifications.id IS '通知编号';
COMMENT ON COLUMN notifications.recipient_id IS '接收人';
COMMENT ON COLUMN notifications.actor_id IS '触发事件的用户';
COMMENT ON COLUMN notifications.kind IS '评论、好友申请或接受；历史记录可含旧领养事件';
COMMENT ON COLUMN notifications.post_id IS '关联帖子，好友事件为空';
COMMENT ON COLUMN notifications.created_at IS '产生时间';
COMMENT ON COLUMN notifications.read_at IS '阅读时间，未读为空';

COMMENT ON TABLE reports IS '用户举报和审核处理结果';
COMMENT ON COLUMN reports.id IS '举报编号';
COMMENT ON COLUMN reports.reporter_id IS '举报用户';
COMMENT ON COLUMN reports.post_id IS '被举报的帖子，与消息二选一';
COMMENT ON COLUMN reports.message_id IS '被举报的消息';
COMMENT ON COLUMN reports.reason IS '举报事由';
COMMENT ON COLUMN reports.decision IS '空为待处理、dismiss驳回、hide隐藏';
COMMENT ON COLUMN reports.reviewer_id IS '处理人';
COMMENT ON COLUMN reports.created_at IS '提交时间';
COMMENT ON COLUMN reports.reviewed_at IS '审核时间';

        INSERT INTO schema_migrations(name, checksum) VALUES ('003_dictionary.sql', 'e2be0f17b505309e709414903b91851b843c733cf1eb4d066ae78c0930280823');
    END IF;
END
$pet_migration$;

-- 004_content_moderation.sql
DO $pet_migration$
BEGIN
    IF EXISTS (SELECT FROM schema_migrations WHERE name = '004_content_moderation.sql' AND checksum <> 'eacb435afdfc887403af31eaa435ef90313d58fe739c4c99561bc8637efa992c') THEN
        RAISE EXCEPTION 'Migration checksum mismatch: 004_content_moderation.sql';
    END IF;
    IF NOT EXISTS (SELECT FROM schema_migrations WHERE name = '004_content_moderation.sql') THEN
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

        INSERT INTO schema_migrations(name, checksum) VALUES ('004_content_moderation.sql', 'eacb435afdfc887403af31eaa435ef90313d58fe739c4c99561bc8637efa992c');
    END IF;
END
$pet_migration$;

COMMIT;
