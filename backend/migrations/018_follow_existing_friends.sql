-- 已成为好友的双方默认互关，后续仍可分别取消关注。
INSERT INTO user_follows (follower_id, followed_id)
SELECT direction.follower, direction.followed
FROM friendships f
CROSS JOIN LATERAL (VALUES (f.user_low, f.user_high), (f.user_high, f.user_low)) direction(follower, followed)
WHERE f.status = 'accepted'
  AND NOT EXISTS (
      SELECT FROM user_blocks b
      WHERE (b.blocker_id, b.blocked_id) IN ((f.user_low, f.user_high), (f.user_high, f.user_low))
  )
ON CONFLICT DO NOTHING;
