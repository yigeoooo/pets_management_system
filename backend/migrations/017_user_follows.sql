CREATE TABLE user_follows (
    follower_id bigint NOT NULL REFERENCES users,
    followed_id bigint NOT NULL REFERENCES users,
    PRIMARY KEY (follower_id, followed_id),
    CHECK (follower_id <> followed_id)
);
CREATE INDEX user_follows_by_followed ON user_follows(followed_id);
COMMENT ON TABLE user_follows IS '用户主动建立的单向关注关系';
COMMENT ON COLUMN user_follows.follower_id IS '发起关注的用户';
COMMENT ON COLUMN user_follows.followed_id IS '被关注的用户';
