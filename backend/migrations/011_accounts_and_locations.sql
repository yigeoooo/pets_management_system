CREATE SEQUENCE public_account_numbers AS bigint START 10000001;
ALTER TABLE users ADD COLUMN account_number text NOT NULL UNIQUE DEFAULT nextval('public_account_numbers')::text;
ALTER TABLE posts ADD COLUMN location_name text NOT NULL DEFAULT '';
ALTER TABLE post_submissions ADD COLUMN location_name text NOT NULL DEFAULT '';
COMMENT ON COLUMN users.account_number IS '注册时分配且保持不变的公开数字账号';
COMMENT ON COLUMN posts.location_name IS '公开版本选定的地点名称，未选择时为空';
COMMENT ON COLUMN post_submissions.location_name IS '本次送审的地点名称，未选择时为空';
