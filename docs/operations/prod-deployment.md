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

`commentmate` 在启动时会自动读取 `/etc/commentmate/commentmate.env`。本地开发时还会自动读取项目根目录 `.env`。同名配置优先级为：

1. 命令行参数
2. 当前进程环境变量
3. 自动加载的 env 文件

LLM 审核命令要求以下变量全部存在：

- `OPENAI_API_KEY`
- `OPENAI_MODEL`
- `OPENAI_BASE_URL`

当前 PROD 的基线配置口径：

```bash
OPENAI_MODEL=deepseek-v4-flash
OPENAI_BASE_URL=https://api.deepseek.com
OPENAI_API_KEY=<当前 PROD 密钥>
```

生产 CLI 审核优先使用系统脚本：

```bash
comm-approve
```

该脚本等价于进入 `/opt/commentmate/app`、source `/etc/commentmate/commentmate.env`，再执行：

```bash
/opt/commentmate/venv/bin/commentmate materials review --limit 10
```

同步 LLM 配置时，只复制 `OPENAI_API_KEY`、`OPENAI_MODEL`、`OPENAI_BASE_URL` 三项，不要改动生产 `COMMENTMATE_DATABASE_URL`。复制后先做只读验证，再开始正式审核。

- `rename-store <名称>`：修改当前门店展示名称。
- `reset-password`：交互式重置前台密码。
- `export-stats <文件>`：导出带 BOM 的 CSV。
- `clear-trial-events`：输入二次确认后清空二维码、扫码和复制测试事件。

## 验证与回滚

发布前后执行后端健康检查、Nginx 语法检查、systemd 状态检查及公网核心流程手测。回滚时恢复上一版 `/opt/commentmate/app` 和前端静态文件，重启 `commentmate.service`；新加坡配置独立于现有 lightbot 配置，可单独移除并 reload Nginx。
