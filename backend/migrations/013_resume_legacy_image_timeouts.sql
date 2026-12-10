-- 旧 worker 在 005 已执行后仍可能把首轮超时的任务直接转人工。
UPDATE post_submissions AS s
SET state = 'waiting', reason = '', available_at = now(), attempts = greatest(attempts, 1)
FROM posts AS p
WHERE p.id = s.post_id AND p.submission_no = s.version
  AND p.published_no < s.version AND p.deleted_at IS NULL AND NOT p.closed
  AND s.state = 'review' AND s.reason = '微信检测超时，请人工复核' AND s.attempts < 10
  AND EXISTS (SELECT FROM submission_media m WHERE m.submission_id = s.id AND m.verdict IS NULL)
  AND NOT EXISTS (SELECT FROM submission_media m WHERE m.submission_id = s.id
                  AND (m.trace_id IS NULL OR m.verdict IN ('review', 'risky')));
