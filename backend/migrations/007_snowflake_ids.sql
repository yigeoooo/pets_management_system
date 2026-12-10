-- 单主 PostgreSQL 负责分配 ID。高 41 位为毫秒，低 12 位为同一逻辑毫秒内序号。
CREATE SEQUENCE snowflake_counter MINVALUE 0 MAXVALUE 9007199254740991 START 0;
COMMENT ON SEQUENCE snowflake_counter IS '持久化最近分配的雪花编号';
CREATE FUNCTION next_snowflake_id() RETURNS bigint
LANGUAGE plpgsql VOLATILE
AS $snowflake$
DECLARE
    candidate bigint;
BEGIN
    -- 会话锁只覆盖分配过程，避免长期占用业务事务锁。
    PERFORM pg_advisory_lock(571032304);
    BEGIN
        SELECT greatest(
            (floor(extract(epoch FROM clock_timestamp()) * 1000)::bigint - 1704067200000) << 12,
            last_value + 1
        ) INTO candidate FROM public.snowflake_counter;
        PERFORM setval('public.snowflake_counter', candidate);
    EXCEPTION WHEN query_canceled OR OTHERS THEN
        PERFORM pg_advisory_unlock(571032304);
        RAISE;
    END;
    PERFORM pg_advisory_unlock(571032304);
    RETURN candidate;
END
$snowflake$;
COMMENT ON FUNCTION next_snowflake_id() IS '单节点雪花编号，序号用尽或时钟回拨时沿用逻辑时钟';

ALTER TABLE users ALTER COLUMN id DROP IDENTITY IF EXISTS, ALTER COLUMN id SET DEFAULT next_snowflake_id();
ALTER TABLE pets ALTER COLUMN id DROP IDENTITY IF EXISTS, ALTER COLUMN id SET DEFAULT next_snowflake_id();
ALTER TABLE pet_ownerships ALTER COLUMN id DROP IDENTITY IF EXISTS, ALTER COLUMN id SET DEFAULT next_snowflake_id();
ALTER TABLE posts ALTER COLUMN id DROP IDENTITY IF EXISTS, ALTER COLUMN id SET DEFAULT next_snowflake_id();
ALTER TABLE comments ALTER COLUMN id DROP IDENTITY IF EXISTS, ALTER COLUMN id SET DEFAULT next_snowflake_id();
ALTER TABLE legacy_adoption_applications ALTER COLUMN id DROP IDENTITY IF EXISTS, ALTER COLUMN id SET DEFAULT next_snowflake_id();
ALTER TABLE conversations ALTER COLUMN id DROP IDENTITY IF EXISTS, ALTER COLUMN id SET DEFAULT next_snowflake_id();
ALTER TABLE messages ALTER COLUMN id DROP IDENTITY IF EXISTS, ALTER COLUMN id SET DEFAULT next_snowflake_id();
ALTER TABLE notifications ALTER COLUMN id DROP IDENTITY IF EXISTS, ALTER COLUMN id SET DEFAULT next_snowflake_id();
ALTER TABLE reports ALTER COLUMN id DROP IDENTITY IF EXISTS, ALTER COLUMN id SET DEFAULT next_snowflake_id();
ALTER TABLE post_submissions ALTER COLUMN id DROP IDENTITY IF EXISTS, ALTER COLUMN id SET DEFAULT next_snowflake_id();
ALTER TABLE moderation_actions ALTER COLUMN id DROP IDENTITY IF EXISTS, ALTER COLUMN id SET DEFAULT next_snowflake_id();

SELECT setval(
    'snowflake_counter',
    GREATEST(
        floor((extract(epoch FROM clock_timestamp()) * 1000 - 1704067200000) * 4096)::bigint,
        COALESCE((SELECT max(id) FROM users), 0),
        COALESCE((SELECT max(id) FROM pets), 0),
        COALESCE((SELECT max(id) FROM pet_ownerships), 0),
        COALESCE((SELECT max(id) FROM posts), 0),
        COALESCE((SELECT max(id) FROM comments), 0),
        COALESCE((SELECT max(id) FROM legacy_adoption_applications), 0),
        COALESCE((SELECT max(id) FROM conversations), 0),
        COALESCE((SELECT max(id) FROM messages), 0),
        COALESCE((SELECT max(id) FROM notifications), 0),
        COALESCE((SELECT max(id) FROM reports), 0),
        COALESCE((SELECT max(id) FROM post_submissions), 0),
        COALESCE((SELECT max(id) FROM moderation_actions), 0)
    ),
    true
);
