# commentMate 工作日志

## 2026-07-13：CLI 审核环境去误导与 DeepSeek 切换收尾

### 目标与问题

- 清理 PROD 主机仓库根目录 `.env` 中会把 CLI 静默带到 `sqlite:///./commentmate-dev.db` 的误导配置。
- 确认评论审核 CLI 已切到 DeepSeek 官方兼容格式，并把生产运维文档从旧的 `mimo-v2.5` / `api.xiaomimimo.com` 口径更新为 DeepSeek。
- 消除在仓库本地 `.venv` 直接运行 `commentmate` 时容易触发的 `No module named 'psycopg'` 问题。

### 已完成

- 将审核服务的 LLM 调用从 `POST /responses` + `input` 切换为 DeepSeek 官方兼容的 `POST /chat/completions` + `messages` + `response_format={"type":"json_object"}`，并兼容解析 `choices[].message.content`。
- 补充并通过审核服务回归测试，锁定 DeepSeek 请求路径、请求体和响应解析。
- 移除根目录 `.env` 的 `COMMENTMATE_DATABASE_URL=sqlite:///./commentmate-dev.db`，改为注释说明：在 PROD 主机上不要在仓库根目录 `.env` 设置数据库地址；生产审核应 source `/etc/commentmate/commentmate.env` 或直接使用 `comm-approve`。
- 移除 API 服务和 Alembic 的 SQLite 隐式兜底：`create_app()` 现在必须显式传入 `database_url` 或设置 `COMMENTMATE_DATABASE_URL`，`alembic.ini` 也不再内置 SQLite 地址。
- 同步更新 `.env.example`，去掉默认 SQLite 数据库地址，并将 LLM 示例口径改为 `deepseek-v4-flash` + `https://api.deepseek.com`。
- 更新生产文档：
  - `docs/operations/prod-deployment.md`：改为 DeepSeek 基线配置，并加入 `comm-approve` 作为审核入口。
  - `docs/operations/prod-business-manual-test.md`：改为 `comm-approve` 命令、DeepSeek 配置口径，并强调只复制 `OPENAI_*` 三项，不要覆盖生产 `COMMENTMATE_DATABASE_URL`。
- 在当前机器创建系统级快捷命令 `/usr/local/bin/comm-approve`，等价于进入 `/opt/commentmate/app`、source `/etc/commentmate/commentmate.env` 后执行 `/opt/commentmate/venv/bin/commentmate materials review --limit 10`。
- 使用 `./.venv/bin/pip install -e '.[dev,api]'` 为仓库本地 Python 3.11 虚拟环境补齐 `psycopg`，使 `./.venv/bin/commentmate` 在 source 生产 env 后也能直连 PostgreSQL，不再因缺包失败。

### 本次涉及文件

- 代码：
  - `src/commentmate/services/material_review.py`
  - `tests/materials/test_review_service.py`
- 配置与文档：
  - `.env`（本地忽略文件，未入库）
  - `.env.example`
  - `docs/operations/prod-deployment.md`
  - `docs/operations/prod-business-manual-test.md`
  - `/usr/local/bin/comm-approve`（系统脚本，未入库）

### 验证结果

- `./.venv/bin/pytest tests/materials/test_review_service.py tests/test_cli_review.py -q`
  - 7 passed。
- `./.venv/bin/python - <<'PY' ... find_spec('psycopg') ... PY`
  - `psycopg True`，本地 `.venv` 已补齐 PostgreSQL 驱动。
- `set -a; source /etc/commentmate/commentmate.env; set +a; ./.venv/bin/commentmate materials stats`
  - 成功读取生产 PostgreSQL，当前素材状态为 `approved=9`、`pending_rewrite=121`。
- `comm-approve --limit 1`
  - 成功进入审核交互；验证时选择 `3` 跳过，未改动正式评论库。

### 事故与经验

- 本次切换 DeepSeek 时，先后暴露出两个独立问题：
  1. 代码最初仍按 `Responses API` 形状请求，和 DeepSeek 官方文档不兼容。
  2. 人工复制 API key 时曾把错误 key 写入 `/etc/commentmate/commentmate.env`，导致多次 401。
- 后续同步 LLM 配置时，必须只改 `OPENAI_API_KEY`、`OPENAI_MODEL`、`OPENAI_BASE_URL`，并在开始正式审核前做一次只读验证，避免把数据库地址或错误密钥一起带入生产命令。

### 当前建议

- 在当前 PROD 主机上，人工审核统一使用 `comm-approve`，不要再从仓库根目录 `.env` 直接启动审核 CLI。
- 任何需要手动探活或查询生产库的仓库内命令，先 source `/etc/commentmate/commentmate.env`，再调用 `./.venv/bin/commentmate` 或 `./.venv/bin/python`。

## 2026-07-11：评论素材聚合第一阶段

### 目标与决策

- 目标是累计 1000 条去重后的原始评论素材，供后续改写使用，不代表 1000 条顾客可见评价。
- Trip.com 采用“来源酒店 + 单条链接”的人工增量操作，每次最多抓取 10 条；不扩展为复杂批量爬虫。
- 美团采用“Markdown 文件 + 来源酒店”的人工增量操作，仅解析高置信度评论正文。
- 导入前必须执行 preview；隐私/质量过滤和精确、近似去重通过后才允许 import。
- 素材存入独立 `review_materials` 和 `material_import_batches` 表，与正式 `reviews` 隔离；第一阶段不调用大模型、不产生顾客可见评价。

### 实施与 PROD 数据

- 增加 Trip.com、美团 Markdown 两类输入，以及 preview、import、stats、JSONL 原子 export 和 recover-export CLI。
- Trip.com 抓取不继承系统 `HTTP_PROXY`、`HTTPS_PROXY`、`ALL_PROXY`；PROD 的 `ALL_PROXY=socks5://127.0.0.1:10808` 曾因缺少 `socksio` 导致抓取失败，最终通过 `httpx.Client(trust_env=False)` 从根因修复。
- 美团已导入 31 条：`博瑞酒店` 19 条，`美团采光样本酒店` 12 条。
- Trip.com 已从用户提供的瑞豪酒店链接解析 10 条，9 条通过并入库，1 条因 `not_hotel_review` 被拒绝。
- 当前 PROD 素材共 40 条：美团 31 条、Trip.com 9 条，状态均为 `pending_rewrite`；正式客户评价仍为 130 条。
- 已处理的美团源文件为 `/tmp/markDown1783764135111.md`、`/tmp/markDown1783769696305.md`、`/tmp/markDown1783769608453.md`。数据库不保存完整源 URL、源文件路径、用户名、日期、商家回复或凭据。
- PROD Alembic 当前为 `20260711_02 (head)`，应用运行素材聚合实现提交 `0b514ea` 及 Trip.com 代理修复提交 `d889dec`。

### 代码、验证与交接

- 设计与实施 Issue：`#8`，已关闭；设计 PR：`#9`，已合并；实施 PR：`#10`，已合并到 `master`，合并提交为 `57c86f8`。
- 实施全量基线：后端 26 passed、覆盖率 78%，Ruff 和 mypy 通过；前端 4 passed、build 通过。
- Trip.com 代理修复复验：`tests/test_trip_reviews.py` 4 passed，Ruff、mypy、`git diff --check` 通过。
- 本机 `make test` 默认使用 Python 3.10，会因项目使用 Python 3.11 的 `datetime.UTC` 在收集阶段失败；`/opt/commentmate/venv` 是 Python 3.11 运行环境但未安装 pytest。不要把该环境问题误判为代理修复回归。
- 公网健康检查 `https://www.ticlaw.cloud/api/health` 在 PR 合并后返回 `{"success":true,"data":{"status":"ok"}}`。
- 操作命令见 `docs/operations/prod-business-manual-test.md` 的“评论素材操作”。后续按相同流程继续接收“Trip.com 链接 + 来源酒店”或“美团 Markdown 路径 + 来源酒店”。

## 2026-07-11：MVP0 PROD 实施与内部验收

### 目标

将已有 dev 闭环生产化，在当前中国大陆 PROD 运行应用和 PostgreSQL，通过新加坡入口、Tailscale 与 Cloudflare 为国内内部验收提供 `https://www.ticlaw.cloud/`。

### 已完成

- Cloudflare 接管 `ticlaw.cloud` DNS，根域与 `www` 均开启代理，用户确认 SSL/TLS 模式已设为 `Full (strict)`。
- 新加坡节点 `150.109.14.64` 增加 `ticlaw.cloud` Nginx 虚拟主机，沿用 Xray 443 -> Nginx 8443 分流；Let's Encrypt 源站证书有效至 2026-10-09。
- 当前 PROD 通过 `commentmate.service` 运行 FastAPI，通过 Tailscale 地址 `100.121.199.103:8180` 向新加坡节点提供静态前端和 API 回源。
- 建立独立 PostgreSQL 数据库、ORM 模型和 Alembic 迁移；MVP0 初始版本为 `20260711_01`，评论素材功能上线后当前版本为 `20260711_02 (head)`。
- 实现门店账号登录、30 天单会话、后登录替换旧会话、登录限速、安全 Cookie 和前台/统计接口认证。
- 实现 04:00 划分营业日、营业日结束后次日 10:00 失效的二维码规则。
- 初始化 100 条门店测试评价和 30 条通用兜底评价，去除城市名称硬编码。
- 增加门店改名、密码重置、CSV 统计导出和内部验收事件清理命令。
- 前端增加登录页、最多选择 3 个卖点、评价真实性提示和剪贴板失败回退。
- 产品负责人完成登录、二维码、顾客评价及复制流程手测并确认通过。

### 代码与 GitHub

- 实施计划：`docs/mvp0-prod-deployment-plan.md`
- GitHub Issue：`#6`
- 功能分支：`feat/mvp0-prod-issue-6`
- PR：`#7`，已合并。
- 计划提交：`9447588`
- 实现提交：`b567afa`

### 验证结果

- `npm --prefix frontend run test:unit`：4 passed。
- `npm --prefix frontend run build`：通过。
- `make lint`（Python 3.11 venv）：Ruff、mypy 通过。
- `make test`（Python 3.11 venv）：14 passed，总覆盖率 77%。
- 公网登录 -> 生成二维码 -> 顾客扫码 -> 3 条候选 -> 复制 -> 完成页：通过。
- 375、768、1280 三种视口检查：无重叠或截断。
- 当前 PROD 的 commentMate、Nginx、PostgreSQL、Tailscale：active。
- 新加坡 Nginx、Xray、Docker、Tailscale 及既有 lightdoor 容器：健康。
- 内部验收事件已清空；当前基线为二维码 0、访问 0、评价 130。

### 运维事实

- 正式入口：`https://www.ticlaw.cloud/`
- 健康检查：`https://www.ticlaw.cloud/api/health`
- 初始前台账号：`13800001111`
- 当前密码仅保存在 root 权限文件 `/etc/commentmate/frontdesk-initial-password`，本日志不记录密码明文。
- PROD 系统默认 `python3` 是 3.10，应用必须使用 `/opt/commentmate/venv` 中的 Python 3.11。
- 当前 PROD 有全局 HTTP 代理；排查 Tailscale 或 Cloudflare 时使用 `curl --noproxy '*'`，避免私网请求被本地代理接管。
- `systemd-resolved` 曾缓存旧大陆 A 记录 `119.91.120.109`；若本机仍看到已过期旧证书，先比较 `dig @1.1.1.1` 与 `getent ahostsv4`，必要时执行 `resolvectl flush-caches`。

### 已知风险与后续

- 按 MVP0 决策暂未配置自动备份和恢复演练。
- Cloudflare 全球网络在中国大陆可能出现瞬时延迟或超时，需用真实移动网络持续观察。
- 单会话只能阻止并发使用，不能阻止不同酒店轮流共享账号。
- 当前产品只完整支持一个门店上下文；新增账号-酒店不是现有 CLI 的安全操作，必须按业务操作文档走代码和迁移变更。
- 评论素材目标尚有 960 条缺口；继续导入时必须先 preview，并保持素材表与正式评价表隔离。
