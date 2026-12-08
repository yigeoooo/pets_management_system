# 毛茸邻里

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
| dev | `npm run build:dev` | `dist/dev/` | `https://8.156.42.130` |

dev 后端位于服务器 `~/project/pets_management_system/backend/`，使用 `pet_social_dev` 和专用私有桶 `pet-social-assets-dev`。以部署账号登录并进入该目录后，执行 `./start.sh` 启动或重启 API 和审核 worker，执行 `./start.sh --logs` 查看最近 80 条并持续跟踪日志，按 Ctrl+C 退出查看。启动脚本检查两个 systemd 服务和 dev 健康接口；重启失败或健康检查超时时会打印最近的服务日志。API 日志记录方法、路由模板、状态码和耗时，worker 日志记录任务编号、尝试次数和处理状态。运行配置在服务器项目根目录的私有 `.env.dev`。Gunicorn 监听服务器回环端口 5080，Nginx 对外监听 443。

当前 IP 站点使用 30 天的临时自签证书。服务器内和通过 SSH 隧道的 HTTPS 访问已验证，公网直连 443 待打通。可先在本机运行 `ssh -N -L 15443:127.0.0.1:443 server`，另一个终端运行 `API_ORIGIN=https://127.0.0.1:15443 npm run build:dev`，在微信开发者工具模拟器中开启本地调试的合法域名及证书校验豁免。切回服务器默认地址时重新运行 `npm run build:dev`。真机使用解析到服务器的域名和受信任证书；同步更新构建默认地址、后端 `PUBLIC_API_ORIGIN`、Nginx 站点、微信合法域名和消息推送 URL。

在已创建的目标库中执行根目录 `init.sql` 即可初始化。相同版本可重复执行并保留业务数据。开发中新增迁移放在 `backend/migrations/`，历史文件保留校验和；从 `backend/` 执行 `uv run python -m pets.migrate --export` 更新单文件安装脚本。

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

分享与领养的新建和修改均产生送审版本。dev 的文字走微信 `msgSecCheck`，每张图片走 `mediaCheckAsync`。所有检查完成或管理员明确通过后公开；编辑期间保留原公开版。超时后重试，连续失败或图片回调超期进入人工队列。local 的模拟账号默认模拟通过，测试微信路径可设 `LOCAL_MODERATION=wechat`；真实微信调用需要近期访问该小程序的有效 OpenID。

1. 配置后端 `.env.dev` 的 `WECHAT_APP_ID`、`WECHAT_APP_SECRET` 和 `PUBLIC_API_ORIGIN`（微信能够访问的 HTTPS API 根地址），并准备对应 PostgreSQL 库、私有 MinIO 桶。
2. 在微信公众平台的小程序消息推送中选择安全模式，URL 指向 `https://实际域名/api/wechat/events`；平台与后端分别填写同一组 Token、EncodingAESKey（后端键名 `WECHAT_PUSH_TOKEN`、`WECHAT_PUSH_AES_KEY`）。接口支持 URL 校验、加密 JSON/XML 推送、验签与重复回调。
3. 在 `backend/` 执行 `APP_ENV=dev uv run python -m pets.migrate`，启动 API，并另起常驻进程 `APP_ENV=dev uv run python -m pets.moderation_worker`。数据库任务租约可在 worker 重启后继续执行。
4. 用两个真实账号发一条带图帖子：作者看见审核中，访客看不到新帖；取得实际图片回调后核对公开结果，再验证管理员下架及作者的消息页。
