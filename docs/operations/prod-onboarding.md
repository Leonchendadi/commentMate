# PROD Agent Onboarding

本文档供接手 commentMate 生产运维的 agent 使用。执行任何写操作前，先阅读 `CLAUDE.md`、`docs/WORKLOG.md`、`docs/operations/prod-deployment.md` 和本文档。

## 1. 环境身份

| 角色 | 主机 | 地址 | 用途 |
|------|------|------|------|
| 当前 PROD | `prod-gz-01` | 公网 `119.91.120.109`；Tailscale `100.121.199.103` | 应用、静态前端、PostgreSQL |
| 新加坡入口 | `demo-sg-01` | 公网 `150.109.14.64`；Tailscale `100.84.74.73` | Cloudflare 回源入口、TLS、反向代理 |
| 公网边缘 | Cloudflare | `ticlaw.cloud` | DNS、边缘证书、代理与防护 |

新加坡 SSH：

```bash
ssh -i /opt/tengOpenClaw.pem root@150.109.14.64
```

私钥权限必须为 `0600`，不得复制到仓库或输出到日志。

## 2. 请求链路

```text
国内用户
  -> Cloudflare
  -> 新加坡 Xray :443
  -> 新加坡 Nginx 127.0.0.1:8443
  -> Tailscale 100.121.199.103:8180
  -> 当前 PROD Nginx
  -> FastAPI 127.0.0.1:8100 / PostgreSQL 127.0.0.1:5432
```

根域 `https://ticlaw.cloud/` 应返回 301 到 `https://www.ticlaw.cloud/`。

## 3. 文件与服务

当前 PROD：

| 项目 | 位置 |
|------|------|
| 应用发布目录 | `/opt/commentmate/app` |
| Python 3.11 venv | `/opt/commentmate/venv` |
| 前端静态文件 | `/opt/commentmate/frontend` |
| 环境文件 | `/etc/commentmate/commentmate.env` |
| 临时验收密码文件 | `/etc/commentmate/frontdesk-initial-password` |
| systemd 单元 | `/etc/systemd/system/commentmate.service` |
| Nginx 回源配置 | `/etc/nginx/sites-available/commentmate-origin.conf` |
| 应用服务 | `commentmate.service` |

新加坡：

| 项目 | 位置 |
|------|------|
| 域名 Nginx 配置 | `/etc/nginx/conf.d/ticlaw.cloud.conf` |
| Xray 配置 | `/usr/local/etc/xray/config.json` |
| TLS 证书 | `/etc/letsencrypt/live/ticlaw.cloud/` |

不要占用或终止现有 lightdoor 使用的 3000、8000、18000、18080、28000、28080 等端口。

## 4. 首次接手检查

先做只读检查：

```bash
git status --short --branch
git log -5 --oneline --decorate
systemctl is-active commentmate nginx postgresql tailscaled
systemctl --no-pager --full status commentmate
journalctl -u commentmate -n 100 --no-pager
ss -ltnp | rg '8100|8180|5432'
curl --noproxy '*' -fsS http://127.0.0.1:8100/api/health
curl --noproxy '*' -fsS -H 'Host: www.ticlaw.cloud' \
  http://100.121.199.103:8180/api/health
curl --noproxy '*' -fsS https://www.ticlaw.cloud/api/health
```

新加坡检查：

```bash
ssh -i /opt/tengOpenClaw.pem root@150.109.14.64 \
  'systemctl is-active nginx xray docker tailscaled; \
   tailscale ping -c 3 100.121.199.103; \
   curl --noproxy "*" -fsS -H "Host: www.ticlaw.cloud" \
     http://100.121.199.103:8180/api/health'
```

## 5. 常用诊断

### 公网 5xx

按顺序检查每一层，不要直接改 Cloudflare：

1. `127.0.0.1:8100` 是否 200。
2. `100.121.199.103:8180` 是否 200。
3. 新加坡是否能直连 `100.121.199.103:8180`。
4. 新加坡 `127.0.0.1:8443` 是否能按 `www.ticlaw.cloud` 返回 200。
5. 最后检查 Cloudflare 公网响应。

### 本机看到旧证书

如果 `dig @1.1.1.1` 返回 Cloudflare IP，但 `getent ahostsv4 www.ticlaw.cloud` 返回 `119.91.120.109`，这是本机 DNS 缓存：

```bash
resolvectl flush-caches
```

不要用 `curl -k` 把证书问题隐藏掉。

### 应用日志

```bash
journalctl -u commentmate --since '30 minutes ago' --no-pager
```

应用异常退出由 systemd 自动重启。修改配置后先检查语法和环境，再重启服务。

## 6. 发布与回滚

所有代码改动必须走 Issue 分支和 PR，不直接提交 `master`。发布前运行：

```bash
npm --prefix frontend run test:unit
npm --prefix frontend run build
PATH="$PWD/.venv/bin:$PATH" make lint
PATH="$PWD/.venv/bin:$PATH" make test
```

发布顺序：数据库迁移 -> 应用文件 -> 前端静态文件 -> systemd 重启 -> 当前 PROD 回源验证 -> 新加坡回源验证 -> 公网验证。

回滚时恢复上一版 `/opt/commentmate/app` 和 `/opt/commentmate/frontend`，再重启 `commentmate.service`。不要删除数据库或执行 Alembic downgrade，除非已验证迁移可逆并获得明确授权。

## 7. 安全边界

- 不在文档、Issue、PR、聊天或 shell history 中记录数据库密码、Cloudflare Token、私钥或前台明文密码。
- 环境文件和密码文件保持 `0600`。
- FastAPI 只监听 `127.0.0.1:8100`；当前 PROD 回源只监听 Tailscale 地址 `100.121.199.103:8180`。
- 不开放 PostgreSQL 公网端口。
- 不停止或覆盖 lightdoor、Xray 及其他共机服务。
- 当前没有自动备份，任何数据结构或批量删除操作都需要额外确认。

