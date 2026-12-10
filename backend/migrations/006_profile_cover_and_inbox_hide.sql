ALTER TABLE profiles ADD COLUMN cover_id uuid REFERENCES media(id);
COMMENT ON COLUMN profiles.cover_id IS '个人主页背景图片';

CREATE TABLE conversation_inbox_hides (
    conversation_id bigint NOT NULL REFERENCES conversations(id),
    user_id bigint NOT NULL REFERENCES users(id),
    hidden_through_message_id bigint NOT NULL DEFAULT 0,
    PRIMARY KEY (conversation_id, user_id)
);
COMMENT ON TABLE conversation_inbox_hides IS '用户在自己的消息列表中隐藏的会话';
COMMENT ON COLUMN conversation_inbox_hides.conversation_id IS '隐藏的会话';
COMMENT ON COLUMN conversation_inbox_hides.user_id IS '执行隐藏的用户';
COMMENT ON COLUMN conversation_inbox_hides.hidden_through_message_id IS '隐藏时最后一条消息编号，新消息到达后会话重新显示';
