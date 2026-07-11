# commentMate

酒店移动端好评辅助工具。MVP0 已实现门店账号登录、前台选卖点生成二维码、顾客扫码选择候选好评、复制评价，以及生成/扫码/复制统计闭环。

## PROD 地址

- 正式入口：`https://www.ticlaw.cloud/`
- 健康检查：`https://www.ticlaw.cloud/api/health`

生产链路和运营命令见 `docs/operations/prod-deployment.md`。前台初始密码只保存在 PROD 的 root 权限文件 `/etc/commentmate/frontdesk-initial-password`，不得提交到仓库。

## Dev 地址

- 本机前端：`http://127.0.0.1:3000/`
- 本机 API：`http://127.0.0.1:8000/api/health`
- demo-sg-01 域名入口：`https://lightbot.cloud/commentmate/`

域名入口通过 Nginx 将 `/commentmate/` 转发到前端 dev server，将 `/commentmate/api/` 转发到 FastAPI。二维码顾客地址示例：

`https://lightbot.cloud/commentmate/customer/<qr-id>`

## 启动

```bash
pip install -e ".[dev,api]"
npm --prefix frontend install
make api
make frontend
```

如需用 `https://lightbot.cloud/commentmate/` 域名路径手测前端，启动前端时使用：

```bash
cd frontend
VITE_API_BASE_URL=/commentmate npx vite --host 0.0.0.0 --port 3000 --base /commentmate/
```

## 验收

```bash
npm --prefix frontend run build
make lint
make test
```
