# commentMate MVP0 生产部署

相关文档：

- 接手与故障诊断：`docs/operations/prod-onboarding.md`
- 业务手测与运营 QA：`docs/operations/prod-business-manual-test.md`
- 本次实施记录：`docs/WORKLOG.md`

## 拓扑

公网流量经 Cloudflare 到新加坡入口，再通过 Tailscale 到当前 PROD。PostgreSQL 和应用进程只位于当前 PROD，应用 API 不直接监听公网地址。

## 运行位置

- 应用：`/opt/commentmate/app`
- Python 环境：`/opt/commentmate/venv`
- 前端静态文件：`/opt/commentmate/frontend`
- 环境文件：`/etc/commentmate/commentmate.env`
- systemd：`commentmate.service`
- 当前 PROD 回源：`100.121.199.103:8180`
- 新加坡入口：`150.109.14.64`，经 Xray 443 转发至 Nginx 8443

## 运营命令

所有命令先加载 `/etc/commentmate/commentmate.env`，再使用 `/opt/commentmate/venv/bin/commentmate`。

- `rename-store <名称>`：修改当前门店展示名称。
- `reset-password`：交互式重置前台密码。
- `export-stats <文件>`：导出带 BOM 的 CSV。
- `clear-trial-events`：输入二次确认后清空二维码、扫码和复制测试事件。

## 验证与回滚

发布前后执行后端健康检查、Nginx 语法检查、systemd 状态检查及公网核心流程手测。回滚时恢复上一版 `/opt/commentmate/app` 和前端静态文件，重启 `commentmate.service`；新加坡配置独立于现有 lightbot 配置，可单独移除并 reload Nginx。
