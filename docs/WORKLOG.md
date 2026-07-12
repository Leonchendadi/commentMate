# commentMate 工作日志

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
