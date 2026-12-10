# 绒宠邻里

微信宠物交友小程序。用户可发布宠物日常或领养帖，通过评论、图片和私信交流。发布者在实际交接后标记已领养；宠物档案仍由原登记人维护。

## 技术与目录

| 目录 | 职责 |
| --- | --- |
| `miniprogram/src/pages/` | 原生微信页面，TypeScript 处理交互，WXML 和 WXSS 负责布局，TDesign 提供图标 |
| `miniprogram/src/api/` | 类型、鉴权、请求、选图上传与环境地址 |
| `backend/pets/routes/` | Flask Blueprint 接收 HTTP 参数、解析登录身份、返回响应 |
| `backend/pets/services/` | 用户、社区、领养、好友、私信、审核和图片处理的业务规则 |
| `backend/pets/repositories/` | SQLAlchemy 2.x 仓储，维护查询、关联、游标分页、更新与并发锁 |
| `backend/pets/models.py` | PostgreSQL 表的类型化 ORM 映射 |
| `init.sql` | 完整建表、约束、索引、数据字典及中文表列注释 |
| `backend/tests/`、`miniprogram/tests/` | API、数据库升级、页面行为和双账号跨端集成测试 |

以消息页为例，`GET /api/conversations` 进入 `routes/messaging.py`，调用 `services/messaging.py` 的 `Messaging.inbox`，再由 `repositories/messaging.py` 的 `MessageRepository.inbox` 根据 ORM 模型一次查询出对方、最后一条消息及未读数，并过滤双向屏蔽。修改私信许可规则看服务层，调整查询或索引看仓储与迁移。调用方继续使用原 HTTP 接口。

## 本地运行

需要 Python 3.11+、uv、Node.js 22、npm、PostgreSQL 和 MinIO。开发环境分别使用根目录 `.env.local` 和 `.env.dev`，字段见相应的 `.example`。每套环境单独设置数据库、私有桶和至少 32 字符的 `APP_SECRET_KEY`。local 的库与桶为 `pet_social_local` 和 `pet-social-assets-local`。数据库须已创建，运行迁移的角色须有目标模式的建表权限；图片服务需对对应桶有读写权限。

```bash
cd backend
uv sync --frozen
uv run python -m pets.migrate
uv run flask --app pets:create_app run --host 127.0.0.1 --port 5080
```

另开终端在项目根目录执行：

```bash
cd miniprogram
npm ci
npm run build:local
```

微信开发者工具导入 `miniprogram/`，配置文件已指定 `dist/local/app/`。本机模拟器可在开发设置中开启“不校验合法域名”，接口地址为 `http://127.0.0.1:5080`。local 登录输入不同的英文账号名即可模拟两个用户；退出后重新登录以切换身份。管理员授权见下文。

## dev 联调

小程序使用独立的完整开发者工具项目目录。从 `miniprogram/` 执行对应命令，随后导入该行的产物目录。运行测试只会重新生成 local 包。

| 环境 | 构建命令 | 导入目录 | 默认 API |
| --- | --- | --- | --- |
| local | `npm run build:local` | `dist/local/` | `http://127.0.0.1:5080` |
| dev | `npm run build:dev` | `dist/dev/` | 微信云托管服务 `petsback` |

dev 后端位于服务器 `~/project/pets_management_system/backend/`，使用 `pet_social_dev` 和专用私有桶 `pet-social-assets-dev`。以部署账号登录并进入该目录后，执行 `./start.sh` 启动或重启 API 和审核 worker，执行 `./start.sh --logs` 查看最近 80 条并持续跟踪日志，按 Ctrl+C 退出查看。启动脚本检查两个 systemd 服务和 dev 健康接口；重启失败或健康检查超时时会打印最近的服务日志。API 日志记录方法、路由模板、状态码和耗时，worker 日志记录任务编号、尝试次数和处理状态。运行配置在服务器项目根目录的私有 `.env.dev`。Gunicorn 监听服务器回环端口 5080，Nginx 对外监听 443。

小程序从项目根目录的 `.env.local` 或 `.env.dev` 读取配置。首次配置可参考同名的 `.example` 模板。在目标环境中填写 `MINIPROGRAM_API_ORIGIN`（接口根地址），dev 还需填写 `MINIPROGRAM_CLOUD_ENV`（微信云环境 ID）和 `MINIPROGRAM_SERVICE`（云托管服务名）。修改后重新打包。dev 的登录和业务 API 使用 `wx.cloud.callContainer`，图片上传使用 `wx.uploadFile`。local 仍支持通过终端变量 `API_ORIGIN` 临时覆盖接口地址。

在全新目标库中执行根目录 `init.sql` 完成初始化。该文件是最终建表定义，字段和注释放在各自的 `CREATE TABLE` 中。已有数据库通过 `backend/migrations/` 中按版本排列的迁移升级，迁移文件发布后保留不变。从 `backend/` 执行 `uv run python -m pets.migrate` 应用尚未执行的迁移。新增迁移后，同时把最终结构合并进 `init.sql`，并登记该文件已包含的迁移版本与校验和。

## 微信服务通知

在公众平台选好当前服务类目允许的一次性模板，在后端设置 `WECHAT_SUBSCRIBE_TEMPLATES`。支持 `message`（私信）、`comment`（评论或回复）和 `like`（点赞）。每项填写实际模板 ID 和两个简短文本关键词的编号。例如私信配置如下，替换其中三项为平台值。

```json
{"message":{"id":"填写模板ID","actor":"thing1","content":"thing2"}}
```

登录后在「我的」点击订阅对应的下一次提醒。发送者昵称、私信或评论摘要（点赞使用帖子标题）最多各 20 字，点击通知可打开相应会话或帖子。模板和用户授权决定实际投递。后台 worker 使用同一小程序的 AppID 与 AppSecret 发送，发送失败不影响互动本身。

## 测试与验收

先在 `miniprogram/` 安装 npm 依赖。前端命令执行类型检查、构建与页面单测；后端命令包含跨端测试，会重新构建 local 小程序，临时启动 HTTP 服务并使用真实 PostgreSQL 和 MinIO。测试使用有建库权限的本地数据库角色及可创建、删除测试桶的本地 MinIO 凭据，测试结束时清理。

```bash
(cd miniprogram && npm test)
(cd backend && uv run python -m pytest -q)
```

业务范围、并发与压测要求见 [需求与验收顺序](docs/REQUIREMENTS.md)。各功能的自动化验收结果、服务器与真机的待办见 [项目进度](docs/PROGRESS.md)。

## 微信账号和管理员

开发者先用自己的微信在目标环境登录一次，在「我的」查看账号编号。服务端通过微信换码得到该 AppID 下的 OpenID，并与这个账号编号关联。核对本人手机显示的编号后，在服务器的 `backend/` 目录执行下列命令，把最后一个参数换为实际数字。返回「我的」即可打开管理员工作台。后续同一微信登录会沿用角色。每个环境分别授权。

```bash
APP_ENV=dev uv run python -m pets.admin grant 账号编号
```

撤权使用同一命令，将 `grant` 换为 `revoke`。兼容旧部署的 `MODERATOR_USER_IDS` 也会授予权限；如该编号仍在名单中，请同步移除并重启 API。没有默认管理员；后台接口逐请求校验身份。账号封禁保留登录、自己的状态、审核通知与退出入口，其他业务访问立即受限。历史帖可以独立下架。审核结果为站内消息，作者删除的内容无法通过管理员恢复重新公开。

## 微信内容安全

分享与领养的新建和修改均产生送审版本。dev 的文字走微信 `msgSecCheck`，每张图片走 `mediaCheckAsync`。文字和所有图片通过后，帖子与图片自动公开。编辑期间保留原公开版。

每个投稿版本最多尝试 10 轮，首次送审算第 1 轮。同一轮内多张图片共用一次计数。微信受理图片后返回任务号，最终结论通过消息推送送达。每轮等待图片回调 30 分钟，所有图片通过后立即发布，到期后 worker 重送仍缺结论的图片。第 10 轮失败后交给管理员，迟到的回调无法改变人工处理状态。微信明确建议复核时直接转人工，明确判定违规时退回。local 模拟账号默认模拟通过，测试微信路径可设 `LOCAL_MODERATION=wechat`。真实微信调用需要近期访问该小程序的有效 OpenID。

云托管部署可在 `backend/` 执行 `python package_cloudrun.py`，向 `petsback` 上传 `dist/petsback.zip`。容器启动时执行迁移并运行 API 和 worker。将 `PUBLIC_API_ORIGIN` 设为微信能直接访问的 HTTPS 服务根地址，小程序消息推送的安全模式 URL 填同一地址下的 `/api/wechat/events`。保持至少一个可持续运行 worker 的实例，或使用独立常驻 worker。升级会重新领取当前版本中只因图片回调超时而待人工复核的投稿。

账号、帖子、评论、私信和审核记录使用 PostgreSQL 雪花编号生成器。编号为 53 位安全整数，适合小程序 JavaScript 精确处理。升级保留现有数据和编号，只为新记录切换生成策略。

1. 配置后端 `.env.dev` 的 `WECHAT_APP_ID`、`WECHAT_APP_SECRET` 和 `PUBLIC_API_ORIGIN`（微信能够访问的 HTTPS API 根地址），并准备对应 PostgreSQL 库、私有 MinIO 桶。
2. 在微信公众平台的小程序消息推送中选择安全模式，URL 指向 `https://实际域名/api/wechat/events`；平台与后端分别填写同一组 Token、EncodingAESKey（后端键名 `WECHAT_PUSH_TOKEN`、`WECHAT_PUSH_AES_KEY`）。接口支持 URL 校验、加密 JSON/XML 推送、验签与重复回调。
3. 在 `backend/` 执行 `APP_ENV=dev uv run python -m pets.migrate`，启动 API，并另起常驻进程 `APP_ENV=dev uv run python -m pets.moderation_worker`。数据库任务租约可在 worker 重启后继续执行。
4. 用两个真实账号发一条带图帖子：作者看见审核中，访客看不到新帖；取得实际图片回调后核对公开结果，再验证管理员下架及作者的消息页。

发帖选点会从微信返回的地址识别城市，地点下方可手动选择所属城市。日常和领养页会尝试定位，定位不可用时可点击「选择城市」浏览。

要启用坐标自动识别城市，在腾讯位置服务控制台为 Key 勾选 WebService API，在微信云托管 `petsback` 的运行环境变量里设置 `TENCENT_MAP_KEY`。选择「签名校验」时，还需将同一 Key 下的 Secret key (SK) 填入后端变量 `TENCENT_MAP_SK`，随支持签名的后端一起发布。若选择「授权 IP」，需允许后端出口 IP。小程序后台也需开通定位接口并补充隐私说明。
