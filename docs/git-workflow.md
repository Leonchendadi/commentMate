# Git Workflow (Free Plan)

> 适用场景：当前仓库未开通 GitHub Team，无法对私有仓库强制执行 rulesets。  
> 目标：用流程纪律替代平台强制，降低误操作风险。

## 1. 强制规则

1. 禁止直接在 `master` 开发和提交。
2. 所有改动必须走：`issue 分支 -> PR -> merge`。
3. 禁止 `git push --force` 到共享分支（尤其 `master`）。
4. PR 合并后 24 小时内清理功能分支（本地与远端）。

## 2. 分支命名规范

- 推荐格式：
  - `feat/v0.0.5-issue-31-weak-network`
  - `fix/issue-88-login-timeout`
  - `docs/issue-101-release-note`
- 一条 issue 对应一个分支，不复用历史功能分支。

## 3. 标准操作流程

1. 同步主分支并新建分支

```bash
git checkout master
git pull origin master
git checkout -b feat/v0.0.5-issue-<id>-<slug>
```

2. 开发与自测（按任务执行对应测试）

```bash
npm --prefix frontend run test:unit
npm --prefix frontend run build
make lint && make test
```

3. 提交并推送

```bash
git add <files>
git commit -m "feat(scope): summary" -m "Closes #<id>"
git push -u origin <branch>
```

4. 创建 PR 并合并到 `master`
   - `base` 选 `master`
   - `compare` 选当前 issue 分支
   - PR 描述必须包含：改动摘要、验证命令、手测结果

5. 合并后同步本地并清理

```bash
git checkout master
git pull origin master
git branch -d <branch>
git push origin --delete <branch>
git fetch --prune
```

## 4. PR 最低检查清单

1. 本地测试已通过（命令与结果可复述）。
2. 关键路径已手测（尤其移动端/弱网/执行动作）。
3. Issue 关联清晰（`Closes #<id>` 或手动关闭说明）。
4. 未混入无关改动。

## 5. 角色约定（人类/Agent 一致）

1. 任何 Agent 不得绕过 PR 直接把功能改动推到 `master`。
2. 文档类小改动也建议走 PR（除紧急 hotfix）。
3. 若出现并行开发冲突，先 rebase 或重建分支，不做强推覆盖。
