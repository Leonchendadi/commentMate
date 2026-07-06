# AGENTS.md

> 本文件为补充索引。核心约束已合并到 `CLAUDE.md`（自动加载）。
> 本文件仅在需要完整操作手册时手动查阅。

## 文档层级说明

| 层级 | 文件 | 加载方式 | 内容 |
|------|------|---------|------|
| L0 全局 | `~/.claude/CLAUDE.md` | 自动 | 运行环境（Tailscale、python3） |
| L1 项目 | `CLAUDE.md` | 自动 | 项目约束 + 行为准则 + 按需索引 |
| L2 参考 | `docs/standards/*.md` | 按需 | 编码规范（后端/前端/review 教训） |
| L3 操作 | `docs/operations/*.md` | 按需 | 操作手册（启动/部署/手测/巡检） |
| L4 状态 | `docs/HANDOVER.md` + `docs/WORKLOG.md` | 按需 | 当前状态与历史 |

## 快速启动（新 Agent）

1. 读 `CLAUDE.md`（已自动加载，确认你看到了"按需阅读索引"表格）
2. 根据任务类型，读对应的 `docs/standards/` 或 `docs/operations/` 文件
3. 如果是接手任务，读 `docs/HANDOVER.md`
4. 开始工作

## 编码规范索引

- 后端 Python：`docs/standards/backend-python.md`
- 前端 Vue/TS：`docs/standards/frontend-vue-ts.md`
- Code Review 教训：`docs/standards/code-review-lessons.md`

## 操作手册索引

- 服务启动策略：`docs/operations/service-startup.md`
- Git 工作流：`docs/git-workflow.md`
- 环境配置：`docs/environments.md`
