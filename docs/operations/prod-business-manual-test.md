# PROD 业务操作与手测

## 1. MVP0 业务流程

1. 酒店前台打开 `https://www.ticlaw.cloud/`。
2. 前台使用门店账号登录；同一账号只保留最后一次登录会话。
3. 前台选择 1-3 个酒店真实具备的卖点并生成二维码。
4. 顾客扫码进入公开顾客页，系统为本次访问锁定 3 条评价候选。
5. 顾客选择符合真实入住体验的评价并复制。
6. 完成页提示顾客返回订单评价页粘贴，不自动跳转或发布。
7. 系统记录二维码生成、扫码和复制事件，不记录顾客 IP、设备标识或身份。

营业日从北京时间 04:00 开始。同一营业日生成的二维码统一在该营业日结束后的次日 10:00 失效。

## 2. 内部业务手测

### 2.1 前台登录

- 打开正式入口，确认显示账号 `13800001111` 和密码输入框。
- 错误密码应显示统一的“账号或密码错误”。
- 正确密码应进入当前门店页面。
- 在第二台设备登录后，第一台设备再次操作应回到登录状态。

### 2.2 生成二维码

- 页面展示正确酒店名称和 6 个卖点。
- 默认选择 3 项；达到 3 项后其他未选卖点不可继续选择。
- 取消一项后可以选择另一项。
- 生成后二维码页显示酒店名、所选卖点、前台话术和二维码。

### 2.3 顾客扫码与复制

- 使用微信扫码、iPhone 相机/Safari 或 Android 相机/Chrome 打开二维码。
- 页面显示酒店名、3 条候选评价和真实性提示。
- 候选内容不得出现未选择的停车、早餐等具体设施承诺。
- 刷新页面后当前访问的候选组保持不变。
- 点击复制后进入完成页，已复制文本与选择内容一致。
- 回到订单评价页确认系统剪贴板中可以粘贴文本。

### 2.4 过期与异常

- 过期二维码应提示联系前台重新生成。
- 断网或 API 异常时页面应显示可理解的错误，不应白屏。
- 裸域 `https://ticlaw.cloud/` 应跳转到 `https://www.ticlaw.cloud/`。

### 2.5 数据核对

手测后导出 CSV，核对生成、扫码、复制数量与实际操作一致。正式试点开始前清除内部验收事件，保留账号、门店、卖点和评价库存。

## 3. 业务运营命令

当前命令会自动读取 `/etc/commentmate/commentmate.env`。如果只是按正式配置执行，不需要手工 `source`。需要临时覆盖时，再先加载或导出环境：

```bash
set -a
. /etc/commentmate/commentmate.env
set +a
CM=/opt/commentmate/venv/bin/commentmate
```

### 修改酒店名称

```bash
$CM rename-store '新的酒店展示名称'
```

验证：

```bash
curl --noproxy '*' -fsS https://www.ticlaw.cloud/api/health
```

随后使用前台账号登录，确认页面和新生成的顾客二维码页显示新名称。

### 修改用户密码

推荐交互式输入，密码不会出现在 shell history：

```bash
$CM reset-password --phone 13800001111
```

不要使用 `curl --data` 或命令参数传明文密码。修改后用无痕窗口登录验证。MVP0 不主动清除修改密码前的已有会话；这是已确认的范围边界。

### 导出统计

```bash
$CM export-stats /tmp/commentmate-stats.csv
```

CSV 包含营业日、二维码生成数、扫码数、复制数、复制率和卖点组合，不包含顾客身份数据。

### 清除内部验收事件

先导出统计，再执行：

```bash
$CM clear-trial-events
```

命令要求输入 `CLEAR` 二次确认。该操作删除二维码、访问和复制事件，保留账号、门店、卖点和评价库存。

## 4. 评论素材操作

素材命令只写独立暂存表，不会直接改变顾客可见评价。

```bash
$CM materials trip-preview '<Trip.com酒店URL>' --hotel '<来源酒店>'
$CM materials trip-import '<Trip.com酒店URL>' --hotel '<来源酒店>'
$CM materials meituan-preview /path/to/input.md --hotel '<来源酒店>'
$CM materials meituan-import /path/to/input.md --hotel '<来源酒店>'
$CM materials stats
$CM materials export /path/to/materials.jsonl --limit 100
$CM materials review --limit 10
```

必须先 preview，检查通过、重复和拒绝计数后再 import。Trip.com 每次固定最多 10 条；美团解析文件内全部高置信度评论。重复导入是幂等操作，新增数应为 0。

导出文件已存在时命令拒绝覆盖。如果 JSONL 已成功落盘但数据库状态未更新，执行：

```bash
$CM materials recover-export /path/to/materials.jsonl
```

不要编辑已导出的 JSONL 后再恢复。素材达到 `exported` 仍不是可展示评论，第一阶段禁止直接插入正式 `reviews` 表。

如果需要把素材审核后发布到正式评价库，使用：

```bash
comm-approve
comm-approve --limit 10
```

正式环境的当前 LLM 配置口径为：

```bash
OPENAI_MODEL=deepseek-v4-flash
OPENAI_BASE_URL=https://api.deepseek.com
OPENAI_API_KEY=<当前 PROD 密钥>
```

`comm-approve` 会自动进入 `/opt/commentmate/app`、source `/etc/commentmate/commentmate.env`，再调用 `/opt/commentmate/venv/bin/commentmate materials review`。优先使用该命令，避免误用仓库根目录 `.env` 或本地 `.venv`。

其中 3 项都视为必填。命令会按以下优先级取值：

1. `materials review` 的命令行参数
2. 当前进程环境变量
3. 自动加载的 `.env` 或 `/etc/commentmate/commentmate.env`

缺少任一项时，审核命令会直接报错，不再使用代码内置默认值。

如果手动同步 LLM 配置，只复制 `OPENAI_API_KEY`、`OPENAI_MODEL`、`OPENAI_BASE_URL`，不要覆盖生产 `COMMENTMATE_DATABASE_URL`。粘贴 API key 后先做一次只读探活或 `comm-approve --limit 1` 跳过验证，避免复制错误后直接进入生产审核。

命令会按创建顺序读取最多 10 条 `pending_rewrite` 素材，逐条展示原文，并由 LLM 给出正式评论正文、卖点和语气的默认建议。管理员对每条素材可选择：

- `1`：直接接受建议并发布
- `2`：修改建议后再发布
- `3`：跳过本条，保留在 `pending_rewrite`
- `4`：删除明显差评，直接物理删除当前 `pending_rewrite` 素材，不发布评论；删除后不可恢复，该素材不会再进入审核队列。

只有确认接受后，系统才会把评论写入正式 `reviews` 表，并把对应素材标记为 `approved`。LLM 建议可能误判卖点或润色过度，发布前必须人工最终确认。

### 批量修改门店专属正式评论正文

需要集中清理“瑞豪国际酒店”正式评论中的负面措辞时，先导出该门店的评论：

```bash
$CM reviews export-edit --store ruihao-international /tmp/ruihao-reviews.jsonl
```

导出不会修改数据库。每行的 `edited_body` 默认等于 `original_body`，正常评论不需要操作；
只修改确实含负面措辞的 `edited_body`。不要修改或删除 `review_id`、`original_body`、
`original_hash`，也不要增加其他字段，否则导入会拒绝整个文件。

修改后必须先执行只读检查：

```bash
$CM reviews import-edit --store ruihao-international /tmp/ruihao-reviews.jsonl --dry-run
```

检查输出中的 `changed_count` 是否等于实际修改数量，`unchanged_count` 是否合理。dry-run
不会写数据库。确认后再正式导入同一个文件：

```bash
$CM reviews import-edit --store ruihao-international /tmp/ruihao-reviews.jsonl
```

正式导入只更新该门店已有正式评论的正文，所有修改在同一事务中完成；任意一行无效时整批
不写入。若导出后数据库正文已变化，旧文件会因冲突被拒绝，此时保留旧文件作为操作记录，
换一个新文件名重新导出并审核。命令不会新增、删除、启用或停用评论，也不会修改卖点、语气
或原始素材。

## 5. 运维 QA

### Q：如何增加一个“账号-酒店”？

当前 MVP0 **不支持通过 CLI 安全新增账号-酒店**，也不支持多门店切换。现有 `reset-password --phone` 在账号不存在时只会把新账号关联到默认门店，不能用于创建新酒店。

增加新的账号-酒店必须作为代码和数据库迁移变更处理：

1. 创建 GitHub Issue，明确酒店 ID、展示名称、登录手机号、真实卖点和评价库存。
2. 在数据层事务中创建唯一 `Store` 和唯一 `Account`，把账号的 `store_id` 关联到新门店。
3. 为新门店导入经过审核的专属评价库存；不能只依赖通用兜底评价。
4. 增加管理命令或受保护运营入口，不使用生产裸 SQL 作为长期流程。
5. 增加测试证明账号只能读取和生成自己门店的数据，二维码和统计不能跨店访问。
6. 走 Issue 分支、测试、PR、迁移和部署流程后，再向酒店交付账号。

在这些能力完成前，不要通过直接插入数据库来模拟多酒店收费账号。

### Q：如何修改用户密码？

执行：

```bash
$CM reset-password --phone <手机号>
```

密码至少 10 个字符。使用交互式输入，不把明文写入文档或命令参数。

### Q：如何修改酒店名称？

当前命令只修改默认门店：

```bash
$CM rename-store '<新名称>'
```

修改后重启应用并完成前台页、二维码页和顾客页验证。

### Q：为什么第二台设备登录后第一台掉线？

这是付费账号的单会话规则。新登录会替换旧会话，用于阻止同一账号并发使用；它不能阻止不同酒店轮流共享密码。

### Q：为什么二维码在凌晨仍可用？

系统按 04:00 划分营业日，并延长到营业日结束后的 10:00，覆盖夜班和 08:00-09:00 的交班时段。

### Q：公网出现 502、504 或超时怎么处理？

按 `docs/operations/prod-onboarding.md` 从当前 PROD API、Tailscale 回源、新加坡 Nginx到 Cloudflare 逐层检查。不要直接扩大公网端口或关闭 TLS 校验。

### Q：如何开始正式试点？

1. 审核酒店名称、真实卖点和全部设施描述。
2. 修改并验证前台密码。
3. 导出并清除内部验收事件。
4. 用酒店现场网络完成一次完整扫码复制流程。
5. 记录 7 天试点开始时间；试点期间不要重置事件数据。
