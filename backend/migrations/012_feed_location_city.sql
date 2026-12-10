ALTER TABLE posts ADD COLUMN location_city text NOT NULL DEFAULT '';
ALTER TABLE post_submissions ADD COLUMN location_city text NOT NULL DEFAULT '';
COMMENT ON COLUMN posts.location_city IS '公开版本地点所属城市，用于同城筛选';
COMMENT ON COLUMN post_submissions.location_city IS '待审版本地点所属城市，审核通过后公开';
