CREATE TABLE message_user_hides (
    message_id bigint NOT NULL REFERENCES messages ON DELETE CASCADE,
    user_id bigint NOT NULL REFERENCES users ON DELETE CASCADE,
    PRIMARY KEY (message_id, user_id)
);
COMMENT ON TABLE message_user_hides IS '用户从自己的聊天记录中删除的私信';
COMMENT ON COLUMN message_user_hides.message_id IS '已删除的私信编号';
COMMENT ON COLUMN message_user_hides.user_id IS '执行删除的会话成员编号';
