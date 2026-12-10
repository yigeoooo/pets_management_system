ALTER TABLE comments ADD COLUMN pinned boolean NOT NULL DEFAULT false;
CREATE UNIQUE INDEX one_pinned_comment_per_post ON comments(post_id) WHERE pinned;

CREATE TABLE comment_likes (
    comment_id bigint NOT NULL REFERENCES comments ON DELETE CASCADE,
    user_id bigint NOT NULL REFERENCES users ON DELETE CASCADE,
    PRIMARY KEY (comment_id, user_id)
);

COMMENT ON COLUMN comments.pinned IS '贴主置顶的评论或回复，每帖最多一条';
COMMENT ON TABLE comment_likes IS '用户对评论及回复的点赞';
COMMENT ON COLUMN comment_likes.comment_id IS '被点赞的评论编号';
COMMENT ON COLUMN comment_likes.user_id IS '点赞用户编号';
