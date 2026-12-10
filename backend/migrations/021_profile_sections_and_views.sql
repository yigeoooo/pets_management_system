ALTER TABLE profiles
    ADD COLUMN posts_public boolean NOT NULL DEFAULT true,
    ADD COLUMN pets_public boolean NOT NULL DEFAULT true,
    ADD COLUMN history_public boolean NOT NULL DEFAULT false;
ALTER TABLE posts ADD COLUMN author_hidden boolean NOT NULL DEFAULT false;
COMMENT ON COLUMN posts.author_hidden IS '作者单独隐藏了该帖，独立于管理员下架状态';
COMMENT ON COLUMN profiles.posts_public IS '个人主页的帖子板块是否向其他用户开放，同时控制帖子社区可见性';
COMMENT ON COLUMN profiles.pets_public IS '个人主页的宠物档案板块是否向其他用户开放';
COMMENT ON COLUMN profiles.history_public IS '个人主页的浏览记录板块是否向其他用户开放';

CREATE TABLE post_views (
    user_id bigint NOT NULL REFERENCES users,
    post_id bigint NOT NULL,
    viewed_at timestamptz NOT NULL DEFAULT now(),
    title text NOT NULL,
    PRIMARY KEY (user_id, post_id)
);
CREATE INDEX post_views_recent ON post_views(user_id, viewed_at DESC);
COMMENT ON TABLE post_views IS '用户最近浏览过的帖子，保留删除后的编号和标题以显示失效记录';
COMMENT ON COLUMN post_views.user_id IS '浏览人';
COMMENT ON COLUMN post_views.post_id IS '帖子编号，不设外键以保留已删除记录';
COMMENT ON COLUMN post_views.viewed_at IS '最近浏览时间';
COMMENT ON COLUMN post_views.title IS '浏览时的帖子标题快照';
