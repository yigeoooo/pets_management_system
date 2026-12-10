CREATE TABLE submission_media_retries (
    trace_id text PRIMARY KEY,
    submission_id bigint NOT NULL,
    position smallint NOT NULL,
    FOREIGN KEY (submission_id, position) REFERENCES submission_media(submission_id, position)
);
COMMENT ON TABLE submission_media_retries IS '图片重送的微信任务编号，供迟到回调匹配原图片';
COMMENT ON COLUMN submission_media_retries.trace_id IS '重送任务编号';
COMMENT ON COLUMN submission_media_retries.submission_id IS '送审版本编号';
COMMENT ON COLUMN submission_media_retries.position IS '图片在送审版本内的位置';

-- Only recover current submissions that timed out after WeChat accepted their images.
UPDATE post_submissions s
SET state = 'waiting', reason = '', attempts = 0, available_at = now()
FROM posts p
WHERE s.post_id = p.id AND s.version = p.submission_no AND p.deleted_at IS NULL
  AND s.state = 'review' AND s.reason = '微信检测超时，请人工复核'
  AND EXISTS (SELECT FROM submission_media m WHERE m.submission_id = s.id AND m.verdict IS NULL)
  AND NOT EXISTS (SELECT FROM submission_media m WHERE m.submission_id = s.id
                  AND (m.trace_id IS NULL OR m.verdict IN ('review', 'risky')));
