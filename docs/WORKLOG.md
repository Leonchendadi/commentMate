# commentMate 工作日志

## 2026-07-11：评论素材聚合第一阶段

- Issue：`#8`。
- 增加 Trip.com 单链接最多 10 条和美团 Markdown 高置信度解析。
- 增加统一隐私/质量过滤、精确及近似去重、素材/批次暂存、统计、JSONL 原子导出与恢复。
- 素材与正式 `reviews` 隔离；本阶段不调用大模型、不产生顾客可见评价。
- 操作命令见 `docs/operations/prod-business-manual-test.md` 的“评论素材操作”。

## 2026-07-11：MVP0 PROD 实施与内部验收

### 目标

将已有 dev 闭环生产化，在当前中国大陆 PROD 运行应用和 PostgreSQL，通过新加坡入口、Tailscale 与 Cloudflare 为国内内部验收提供 `https://www.ticlaw.cloud/`。

### 已完成

- Cloudflare 接管 `ticlaw.cloud` DNS，根域与 `www` 均开启代理，用户确认 SSL/TLS 模式已设为 `Full (strict)`。
- 新加坡节点 `150.109.14.64` 增加 `ticlaw.cloud` Nginx 虚拟主机，沿用 Xray 443 -> Nginx 8443 分流；Let's Encrypt 源站证书有效至 2026-10-09。
- 当前 PROD 通过 `commentmate.service` 运行 FastAPI，通过 Tailscale 地址 `100.121.199.103:8180` 向新加坡节点提供静态前端和 API 回源。
- 建立独立 PostgreSQL 数据库、ORM 模型和 Alembic 迁移，当前版本为 `20260711_01 (head)`。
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
- PR：`#7`，状态为 Open、Mergeable；生产当前运行该分支提交 `b567afa`。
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
- PR `#7` 尚未合并；合并前不要在 `master` 重做或覆盖生产改动。
