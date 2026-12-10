ALTER TABLE notifications DROP CONSTRAINT notifications_kind_check,
    ADD CHECK (kind IN ('comment', 'like', 'friend_request', 'friend_accepted', 'adoption_request', 'adoption_update', 'moderation'));

CREATE TABLE wechat_subscriptions (
    id bigint PRIMARY KEY DEFAULT next_snowflake_id(),
    user_id bigint NOT NULL REFERENCES users,
    template_id text NOT NULL,
    event_data jsonb,
    available_at timestamptz NOT NULL DEFAULT now(),
    attempts smallint NOT NULL DEFAULT 0
);
CREATE UNIQUE INDEX wechat_subscription_pending ON wechat_subscriptions(user_id, template_id) WHERE event_data IS NULL;
COMMENT ON TABLE wechat_subscriptions IS '一次性微信提醒的授权和待发送消息';
COMMENT ON COLUMN wechat_subscriptions.id IS '授权编号';
COMMENT ON COLUMN wechat_subscriptions.user_id IS '接收提醒的用户';
COMMENT ON COLUMN wechat_subscriptions.template_id IS '微信公众平台模板编号';
COMMENT ON COLUMN wechat_subscriptions.event_data IS '已匹配的事件消息，空值表示等待下一次事件';
COMMENT ON COLUMN wechat_subscriptions.available_at IS '最早尝试发送的时间';
COMMENT ON COLUMN wechat_subscriptions.attempts IS '已尝试发送次数';
