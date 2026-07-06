# CLAUDE.md

> 本文件是 Claude Code 在此项目中的核心配置文件。
> MiMo Code / Codex 用户请阅读 `AGENTS.md`。

## 启动必读硬规则

以下规则必须在每次接手任务时进入工作记忆，不能依赖"文件已加载"的隐式假设：

1. **读取本文件不能只读前 N 行**：先用 `rg -n "^## " CLAUDE.md` 扫描全部二级标题，再按任务读取相关章节；至少必须覆盖本节、`Agent 启动协议`、`行为准则`、`GitHub CLI 避坑`、`Git 工作流（强制）`。
2. **GitHub CLI 正文默认用文件传入**：任何 `gh issue create/edit/comment`、`gh pr create/edit/comment`，只要正文超过一行或包含 Markdown，必须使用 `--body-file`；不要用 `--body "..."` 内联正文。
3. **不临时判断反引号风险**：复杂正文一律写入临时文件后传给 `gh`。`--body "..."` 只允许用于一句话、无 Markdown、无 shell 特殊字符的简单正文。
4. **GitHub 正文操作后必须复验**：创建或编辑后立即执行 `gh issue view <id> --json body` 或 `gh pr view <id> --json body`，确认正文没有丢失代码片段、没有串入命令输出。

## 项目简介

commentMate — 酒店移动端好评辅助工具。前台选择卖点 → 生成二维码 → 顾客扫码 → 选择好评 → 复制 → 粘贴到 OTA 评价页。

## 常用命令

```bash
make install-dev    # 安装开发依赖（含 API 和测试工具）
make test           # 运行测试（pytest -v）
make test-cov       # 测试 + 覆盖率
make lint           # ruff check + mypy strict
make format         # black + ruff --fix
make api            # 启动 API 服务（uvicorn, port 8000）
make frontend       # 启动前端开发服务器（vite, port 3000）
```

## 代码规范（摘要）

- Python 3.11+，类型注解必须通过 mypy strict
- Black 格式化，行宽 100；Ruff 规则集：E, F, I, N, W, UP, B, C4, SIM
- 测试用 pytest + pytest-asyncio，asyncio_mode = "auto"，异步测试用 `@pytest.mark.asyncio`
- 前端：Vue 3 + TypeScript strict，Tailwind CSS v3（**禁止 v4**）

> 完整编码规范见按需阅读索引（本文件末尾）。

## 架构要点

```
src/commentmate/
  core/       # 核心业务逻辑（卖点管理、评价生成）
  api/        # FastAPI REST 接口
    routers/  # 按领域拆分的路由模块（auth, store, review, qrcode）
  services/   # 业务逻辑层
  db/         # SQLAlchemy ORM 模型 + 数据库引擎
  utils/      # 通用工具（logger 等）
frontend/
  src/
    api/          # 后端 API 调用模块
    components/   # 可复用 Vue 组件（PascalCase 命名）
    composables/  # Composition API 函数
    views/        # 页面级组件（对应路由）
    types/        # 共享 TypeScript 接口定义
    router/       # Vue Router 配置
    stores/       # 全局状态管理
tests/            # 测试，与 src 结构对应
```

## 产品约束（MVP0 阶段）

### 目标用户
酒店前台（操作人）、酒店老板/总经理（付费决策人）、顾客（最终使用人）

### 做与不做
- **做**：手机移动端体验、前台登录、卖点选择、二维码生成、顾客好评候选、复制评价
- **不做**：桌面端、完整后台、多角色权限、平台选择、OTA 跳转、自动发评价、养生馆/按摩馆定制

### 核心流程
1. 前台已登录 → 选择卖点 → 生成二维码
2. 顾客扫码 → 看到好评候选 → 选择并复制
3. 完成页提示回订单评价页粘贴

## 行为准则

1. **不确定时先保守执行**，给出假设与风险，等待确认后再继续。
2. **禁止破坏性操作**（`rm -rf`、`git reset --hard`、`git push --force`、回滚他人改动），除非收到明确指令。
3. **禁止在 master 直接提交**，一律走 `issue 分支 → PR → merge`。
4. **禁止向共享分支 force push**。PR 合并后 24 小时内清理功能分支。

## 文档优先级

1. 平台/System 指令 > 本文件 > 其他文档。
2. 不确定时先保守执行，给出假设与风险，等待确认后再继续。
3. 未经明确要求，不做破坏性操作（如 `rm`、`git reset --hard`、回滚他人改动）。

## Agent 启动协议

新 Agent 接手任务时，必须：

1. 确认本文件已加载，并先读取顶部 `启动必读硬规则`。
2. 用 `rg -n "^## " CLAUDE.md` 扫描全部二级标题，避免只读前 N 行导致中后部强制规则漏入工作记忆。
3. 检查你能看到"按需阅读索引"表格。
4. 根据任务类型，读取对应的 `docs/standards/` 或 `docs/operations/` 文件（见末尾索引）。
5. 如果是接手任务，读 `docs/HANDOVER.md` → `docs/WORKLOG.md`。
6. 输出启动摘要（≤6 条）：当前目标、分支状态、已完成/未完成、主要风险、建议下一步。

## 交接与记录规范

- 记录拆分规则（用于避免多 Agent 冲突）：
  - 每个 Agent 只写自己的拆分文件，文件名后缀取当前 Agent 的 `session-id`。
  - HANDOVER 拆分文件：`docs/handover/agent-<session-id>.md`
  - WORKLOG 拆分文件：`docs/worklog/agent-<session-id>.md`
  - 非"文档汇总代理 Agent"不得直接修改 `docs/HANDOVER.md` 与 `docs/WORKLOG.md`。
  - 由"文档汇总代理 Agent"统一把各 `agent-<session-id>.md` 合并到总览文件。
- session 级拆分文档提交策略（强制）：
  - `docs/handover/agent-<session-id>.md` 与 `docs/worklog/agent-<session-id>.md` 仅作为本地文件使用，默认不提交到 Git。
  - 仅在收到明确指令时，才执行"向上汇总"到 `docs/HANDOVER.md` / `docs/WORKLOG.md` 并提交。
  - 向上汇总提交时，不携带 session 拆分文档内容改动（保持拆分文档本地态）。
- Issue 工作流要求：
  - 完成 Issue 修复后，必须先提交并推送到 GitHub。
  - 推送后需关联关闭该 Issue（优先在提交信息中使用 `Closes #<issue>`，若未自动关闭则手动执行 `gh issue close <issue>`）。
- 记录必须包含：改动文件、改动原因、验证命令与结果、未解决问题与建议下一步。

## 交付验收标准

每次交付必须包含：

1. **改动说明**（做了什么、为什么）
2. **文件清单**（带路径）
3. **验证结果**（执行了什么命令、成功/失败）
4. **风险与后续建议**

最低验收命令：

```bash
make lint && make test
```

涉及前端或 Docker 部署时，验收命令升级为：

```bash
npm --prefix frontend run build
make lint && make test
```

## Plan 文档规范（强制）

Plan 的职责是**约束边界和验收标准**，不是写代码。写成代码清单会导致 review 循环膨胀、改动成本放大。

### Plan 应该写

1. **目标与边界**：做什么、不做什么、为什么
2. **关键技术决策**：选 A 而不是 B，以及决策依据
3. **改动范围**：哪些文件、各自职责（一句话）
4. **验收标准**：怎么证明做完了（命令 + 预期结果）

### Plan 不应该写

- 完整代码实现（留给实现者）
- 完整测试代码（用验收标准替代）
- 逐行修改位置（"改第 82 行"这类标注）
- 超过 1 页的篇幅（简单功能）或 2 页（复杂功能）

## Git 工作流（强制）

核心规则：
- 分支命名：`feat/<简述>`、`fix/<简述>`、`refactor/<简述>`
- commit message 关联 issue：`Closes #<id>`
- 完成 Issue 修复后必须：先 `commit + push` 到 issue 分支 → 创建/合并 PR 到 master → 关联关闭 issue
- PR 合并后 24 小时内清理功能分支

## GitHub CLI 避坑

强制规则：任何 `gh issue create/edit/comment`、`gh pr create/edit/comment`，只要正文超过一行或包含 Markdown，默认使用 `--body-file`。不要用 `--body "..."` 内联正文。

- 不判断"有没有反引号"：复杂正文一律走临时文件。
- `--body "..."` 只允许用于一句话、无 Markdown、无 shell 特殊字符的简单正文。
- 创建/编辑后必须立即复验：`gh issue view <id> --json body` 或 `gh pr view <id> --json body`。

```bash
# 1. 用 heredoc 写临时文件
cat > /tmp/issue-body.md <<'EOF'
正文内容，可以安全包含 `反引号`、$变量、各种特殊字符
EOF

# 2. 用 --body-file 传入
gh issue create --title "标题" --body-file /tmp/issue-body.md

# 3. 创建/编辑后必须复验
gh issue view <id> --json body
```

## 开发注意事项

- API 响应统一格式：`{"success": bool, "data": ...}` 或 `{"success": false, "error": "..."}`
- 评价内容应自然、本地化，避免模板化
- 候选评价之间要有语气差异

---

## Grill-Me 协议（计划/设计审查）

> 适配自 [mattpocock/skills](https://github.com/mattpocock/skills/tree/main/skills/productivity/grill-me) 的 grill-me 技能。
> 当用户说 "grill me"、"审查计划"、"挑战这个方案" 时启动本协议。

### 启动条件

用户提交了一个计划、设计方案、架构决策，想要被"烤问"以暴露弱点。

### 执行流程

1. **确认目标**：先问用户"你想让我审查什么？"，拿到具体的计划/设计文档或描述。
2. **无情提问**：像一个苛刻的技术面试官，连续提出尖锐问题。每次只问一个问题，等用户回答后再问下一个。
3. **追问方向**（按优先级）：
   - **边界条件**：这个方案在什么情况下会失效？
   - **隐含假设**：你假设了什么没有明说的前提？
   - **失败模式**：如果 X 出错了，会怎样？
   - **替代方案**：为什么不用 Y？Y 的优劣是什么？
   - **范围蔓延**：这个"小改动"会不会牵连出更大的问题？
   - **验收盲区**：你怎么证明它真的 work 了？
4. **不给答案**：只提问，不主动提供解决方案。逼用户自己想清楚。
5. **结束标志**：当用户说"够了"、"我没想到这些"、或你判断关键弱点已暴露时，输出一份"烤问报告"：
   - 暴露的假设清单
   - 未覆盖的边界条件
   - 建议补充的验证步骤

### 语气

直接、不留情面、但尊重。像一个资深工程师 review 你的方案，不是刁难，是帮你变强。

---

## 按需阅读索引

> 以下文档不自动加载，请根据当前任务类型主动读取对应文件。

| 当前任务 | 必读文档 |
|---------|---------|
| 审查计划/设计（grill me） | 本文件 `Grill-Me 协议` 章节 |
| 改后端 Python 代码 | `docs/standards/backend-python.md` |
| 改前端 Vue/TS 代码 | `docs/standards/frontend-vue-ts.md` |
| Code Review | `docs/standards/code-review-lessons.md` |
| 接手新任务 | `docs/HANDOVER.md` → `docs/WORKLOG.md` |
| 启动/部署服务 | `docs/operations/service-startup.md` |
| Git 操作细节 | `docs/git-workflow.md` |
| 环境配置细节 | `docs/environments.md` |
