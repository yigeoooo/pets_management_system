DROP INDEX one_user_report;
CREATE UNIQUE INDEX one_user_report ON reports(reporter_id, target_user_id)
    WHERE target_user_id IS NOT NULL AND decision IS NULL;
