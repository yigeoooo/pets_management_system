COMMENT ON TABLE schema_migrations IS '数据库迁移执行记录';
COMMENT ON COLUMN schema_migrations.name IS '迁移文件名';
COMMENT ON COLUMN schema_migrations.checksum IS '文件内容的SHA256校验值';
COMMENT ON COLUMN schema_migrations.applied_at IS '成功执行时间';

COMMENT ON TABLE users IS '微信登录账号';
COMMENT ON COLUMN users.id IS '用户编号';
COMMENT ON COLUMN users.openid IS '当前小程序内的微信用户标识';
COMMENT ON COLUMN users.created_at IS '首次登录时间';

COMMENT ON TABLE sessions IS '服务端登录会话，退出时物理删除';
COMMENT ON COLUMN sessions.token_hash IS '会话令牌的摘要';
COMMENT ON COLUMN sessions.user_id IS '登录用户';
COMMENT ON COLUMN sessions.expires_at IS '失效时间';

COMMENT ON TABLE media IS '私有桶图片元数据';
COMMENT ON COLUMN media.id IS '图片编号，同时为桶内对象键';
COMMENT ON COLUMN media.uploader_id IS '上传用户';
COMMENT ON COLUMN media.content_type IS '处理后的图片格式';
COMMENT ON COLUMN media.byte_size IS '写入桶的字节数';
COMMENT ON COLUMN media.created_at IS '上传时间';

COMMENT ON TABLE profiles IS '用户可编辑资料与消息偏好';
COMMENT ON COLUMN profiles.user_id IS '所属账号';
COMMENT ON COLUMN profiles.nickname IS '展示昵称';
COMMENT ON COLUMN profiles.avatar_id IS '头像图片，空值表示默认头像';
COMMENT ON COLUMN profiles.bio IS '个人简介';
COMMENT ON COLUMN profiles.city IS '公开展示城市';
COMMENT ON COLUMN profiles.accepts_strangers IS '是否允许陌生人发送首次咨询';

COMMENT ON TABLE pet_species IS '宠物种类字典';
COMMENT ON COLUMN pet_species.code IS '稳定的种类代码';
COMMENT ON COLUMN pet_species.label IS '中文显示名';

COMMENT ON TABLE pets IS '宠物档案，归档保留历史帖子关联';
COMMENT ON COLUMN pets.id IS '宠物编号';
COMMENT ON COLUMN pets.name IS '宠物名字';
COMMENT ON COLUMN pets.species_code IS '所属种类';
COMMENT ON COLUMN pets.breed IS '主人填写的品种描述';
COMMENT ON COLUMN pets.sex IS 'male公、female母、unknown未知';
COMMENT ON COLUMN pets.birth_date IS '出生日期，可留空';
COMMENT ON COLUMN pets.description IS '性格和其他介绍';
COMMENT ON COLUMN pets.archived_at IS '归档时间，空值表示使用中';

COMMENT ON TABLE pet_ownerships IS '宠物档案的管理人及历史';
COMMENT ON COLUMN pet_ownerships.id IS '持有记录编号';
COMMENT ON COLUMN pet_ownerships.pet_id IS '所属宠物';
COMMENT ON COLUMN pet_ownerships.user_id IS '持有人';
COMMENT ON COLUMN pet_ownerships.started_at IS '起始时间';
COMMENT ON COLUMN pet_ownerships.ended_at IS '结束时间，空值表示当前持有人';

COMMENT ON TABLE pet_media IS '宠物相册图片及显示顺序';
COMMENT ON COLUMN pet_media.pet_id IS '宠物档案';
COMMENT ON COLUMN pet_media.position IS '从零开始的顺序';
COMMENT ON COLUMN pet_media.media_id IS '图片编号';

COMMENT ON TABLE posts IS '社区动态公共内容，删除后隐藏';
COMMENT ON COLUMN posts.id IS '帖子编号';
COMMENT ON COLUMN posts.author_id IS '发布用户';
COMMENT ON COLUMN posts.kind IS 'share生活或adoption领养';
COMMENT ON COLUMN posts.title IS '标题';
COMMENT ON COLUMN posts.body IS '正文';
COMMENT ON COLUMN posts.created_at IS '发布时间';
COMMENT ON COLUMN posts.deleted_at IS '删除或审核隐藏时间，空值表示正常';

COMMENT ON TABLE share_pets IS '分享帖关联的宠物档案';
COMMENT ON COLUMN share_pets.post_id IS '分享帖编号';
COMMENT ON COLUMN share_pets.pet_id IS '关联的宠物';

COMMENT ON TABLE post_media IS '帖子配图及显示顺序';
COMMENT ON COLUMN post_media.post_id IS '所属帖子';
COMMENT ON COLUMN post_media.position IS '从零开始的顺序';
COMMENT ON COLUMN post_media.media_id IS '图片编号';

COMMENT ON TABLE comments IS '帖子评论及回复，删除保留回复位置';
COMMENT ON COLUMN comments.id IS '评论编号';
COMMENT ON COLUMN comments.post_id IS '所属帖子';
COMMENT ON COLUMN comments.author_id IS '评论者';
COMMENT ON COLUMN comments.parent_id IS '同帖父评论，空值为直接评论';
COMMENT ON COLUMN comments.body IS '评论正文，支持表情';
COMMENT ON COLUMN comments.created_at IS '发表时间';
COMMENT ON COLUMN comments.deleted_at IS '删除时间，空值表示可见';

COMMENT ON TABLE comment_media IS '评论配图';
COMMENT ON COLUMN comment_media.comment_id IS '所属评论';
COMMENT ON COLUMN comment_media.position IS '从零开始的顺序';
COMMENT ON COLUMN comment_media.media_id IS '图片编号';

COMMENT ON TABLE post_likes IS '用户对帖子的点赞，取消时移除关系';
COMMENT ON COLUMN post_likes.post_id IS '帖子编号';
COMMENT ON COLUMN post_likes.user_id IS '点赞用户';

COMMENT ON TABLE adoption_listings IS '领养帖的咨询条件与展示状态';
COMMENT ON COLUMN adoption_listings.post_id IS '领养帖编号';
COMMENT ON COLUMN adoption_listings.pet_id IS '关联宠物，可为空';
COMMENT ON COLUMN adoption_listings.city IS '交接城市';
COMMENT ON COLUMN adoption_listings.requirements IS '领养条件';
COMMENT ON COLUMN adoption_listings.status IS 'open待领养、adopted已领养、withdrawn已撤下';
COMMENT ON COLUMN adoption_listings.version IS '状态并发更新版本';
COMMENT ON COLUMN adoption_listings.updated_at IS '最近一次状态更新时间';

COMMENT ON TABLE legacy_adoption_applications IS '旧版领养申请存档，仅保留历史';
COMMENT ON COLUMN legacy_adoption_applications.id IS '旧申请编号';
COMMENT ON COLUMN legacy_adoption_applications.post_id IS '领养帖编号';
COMMENT ON COLUMN legacy_adoption_applications.applicant_id IS '申请用户';
COMMENT ON COLUMN legacy_adoption_applications.introduction IS '申请说明';
COMMENT ON COLUMN legacy_adoption_applications.status IS '旧流程中的申请状态';
COMMENT ON COLUMN legacy_adoption_applications.created_at IS '申请时间';

COMMENT ON TABLE friendships IS '每对用户唯一的好友关系';
COMMENT ON COLUMN friendships.user_low IS '编号较小的一方';
COMMENT ON COLUMN friendships.user_high IS '编号较大的一方';
COMMENT ON COLUMN friendships.requester_id IS '申请发起人';
COMMENT ON COLUMN friendships.status IS 'pending待处理、accepted好友、declined已拒绝、removed已解除';
COMMENT ON COLUMN friendships.updated_at IS '关系变更时间';

COMMENT ON TABLE user_blocks IS '单向屏蔽，解除时移除此关系';
COMMENT ON COLUMN user_blocks.blocker_id IS '执行屏蔽的用户';
COMMENT ON COLUMN user_blocks.blocked_id IS '被屏蔽用户';

COMMENT ON TABLE conversations IS '一对一私信会话和消息请求状态';
COMMENT ON COLUMN conversations.id IS '会话编号';
COMMENT ON COLUMN conversations.user_low IS '编号较小的一方';
COMMENT ON COLUMN conversations.user_high IS '编号较大的一方';
COMMENT ON COLUMN conversations.initiator_id IS '本轮请求发起方';
COMMENT ON COLUMN conversations.status IS 'new待重新联系、pending待接受、accepted可聊天、declined已拒绝';
COMMENT ON COLUMN conversations.request_after_id IS '本轮陌生人请求之前的最后消息编号';

COMMENT ON TABLE messages IS '用户私信与可选领养帖引用';
COMMENT ON COLUMN messages.id IS '服务端消息编号';
COMMENT ON COLUMN messages.conversation_id IS '所属会话';
COMMENT ON COLUMN messages.sender_id IS '发送用户';
COMMENT ON COLUMN messages.client_id IS '客户端生成的重试去重标识';
COMMENT ON COLUMN messages.body IS '消息正文';
COMMENT ON COLUMN messages.created_at IS '发送时间';
COMMENT ON COLUMN messages.post_id IS '咨询的领养帖，可为空';
COMMENT ON COLUMN messages.hidden_at IS '审核隐藏时间';

COMMENT ON TABLE message_media IS '消息附带图片';
COMMENT ON COLUMN message_media.message_id IS '所属消息';
COMMENT ON COLUMN message_media.position IS '从零开始的顺序';
COMMENT ON COLUMN message_media.media_id IS '图片编号';

COMMENT ON TABLE conversation_reads IS '每个会话参与者的已读游标';
COMMENT ON COLUMN conversation_reads.conversation_id IS '所属会话';
COMMENT ON COLUMN conversation_reads.user_id IS '阅读者';
COMMENT ON COLUMN conversation_reads.last_message_id IS '已读的最大消息编号';

COMMENT ON TABLE notifications IS '用户站内提醒';
COMMENT ON COLUMN notifications.id IS '通知编号';
COMMENT ON COLUMN notifications.recipient_id IS '接收人';
COMMENT ON COLUMN notifications.actor_id IS '触发事件的用户';
COMMENT ON COLUMN notifications.kind IS '评论、好友申请或接受；历史记录可含旧领养事件';
COMMENT ON COLUMN notifications.post_id IS '关联帖子，好友事件为空';
COMMENT ON COLUMN notifications.created_at IS '产生时间';
COMMENT ON COLUMN notifications.read_at IS '阅读时间，未读为空';

COMMENT ON TABLE reports IS '用户举报和审核处理结果';
COMMENT ON COLUMN reports.id IS '举报编号';
COMMENT ON COLUMN reports.reporter_id IS '举报用户';
COMMENT ON COLUMN reports.post_id IS '被举报的帖子，与消息二选一';
COMMENT ON COLUMN reports.message_id IS '被举报的消息';
COMMENT ON COLUMN reports.reason IS '举报事由';
COMMENT ON COLUMN reports.decision IS '空为待处理、dismiss驳回、hide隐藏';
COMMENT ON COLUMN reports.reviewer_id IS '处理人';
COMMENT ON COLUMN reports.created_at IS '提交时间';
COMMENT ON COLUMN reports.reviewed_at IS '审核时间';
