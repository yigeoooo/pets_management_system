-- 部分旧任务在取得微信图片任务号之前即以超时结束。重新走 pending 的送审流程。
UPDATE post_submissions AS s
SET state = 'pending', reason = '', available_at = now()
FROM posts AS p
WHERE p.id = s.post_id AND p.submission_no = s.version
  AND p.published_no < s.version AND p.deleted_at IS NULL AND NOT p.closed
  AND s.state = 'review' AND s.reason = '微信检测超时，请人工复核' AND s.attempts < 10
  AND EXISTS (SELECT FROM submission_media m WHERE m.submission_id = s.id
              AND m.trace_id IS NULL AND m.verdict IS NULL)
  AND NOT EXISTS (SELECT FROM submission_media m WHERE m.submission_id = s.id
                  AND m.verdict IN ('review', 'risky'));
