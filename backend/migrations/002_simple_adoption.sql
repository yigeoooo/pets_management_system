-- 保留原迁移的校验和与曾经提交的申请记录。
ALTER TABLE adoption_applications RENAME TO legacy_adoption_applications;
DROP INDEX one_open_listing_per_pet;
ALTER TABLE adoption_listings DROP CONSTRAINT adoption_listings_status_check;
UPDATE adoption_listings SET status = CASE status
    WHEN 'completed' THEN 'adopted' WHEN 'cancelled' THEN 'withdrawn' ELSE 'open' END;
ALTER TABLE adoption_listings ADD CHECK (status IN ('open','adopted','withdrawn'));
ALTER TABLE adoption_listings ALTER COLUMN pet_id DROP NOT NULL;
ALTER TABLE adoption_listings ADD COLUMN version integer NOT NULL DEFAULT 1;
ALTER TABLE adoption_listings ADD COLUMN updated_at timestamptz NOT NULL DEFAULT now();
CREATE UNIQUE INDEX one_open_listing_per_pet ON adoption_listings(pet_id) WHERE status='open';
ALTER TABLE comments ADD COLUMN deleted_at timestamptz;
ALTER TABLE messages ADD COLUMN post_id bigint REFERENCES posts;
ALTER TABLE messages ADD COLUMN hidden_at timestamptz;
ALTER TABLE conversations ADD COLUMN request_after_id bigint NOT NULL DEFAULT 0;
CREATE TABLE reports (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    reporter_id bigint NOT NULL REFERENCES users,
    post_id bigint REFERENCES posts,
    message_id bigint REFERENCES messages,
    reason text NOT NULL,
    decision text CHECK (decision IN ('dismiss','hide')),
    reviewer_id bigint REFERENCES users,
    created_at timestamptz NOT NULL DEFAULT now(),
    reviewed_at timestamptz,
    CHECK (num_nonnulls(post_id,message_id)=1)
);
CREATE UNIQUE INDEX one_post_report ON reports(reporter_id,post_id);
CREATE UNIQUE INDEX one_message_report ON reports(reporter_id,message_id);
ALTER TABLE conversations DROP CONSTRAINT conversations_status_check;
ALTER TABLE conversations ADD CHECK (status IN ('new','pending','accepted','declined'));
