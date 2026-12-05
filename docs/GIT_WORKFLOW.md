# Git 分支、Issue、PR 与发版规范

## 1. 铁律
- **禁止直接 `git push main`**；任何代码或规则修改必须基于最新 `main` 开独立分支并提 PR。
- 1 个 Issue 只对应 1 个清晰主题，1 个 PR 必须通过 `Closes #<id>` 绑定对应 Issue。

## 2. 分支命名
- 修 Bug：`fix/<short-slug>`（如 `fix/anti-blend-cross-dataset`）
- 新功能：`feat/<short-slug>`（如 `feat/diagnose-canonical-window`）
- 文档/治理：`chore/<short-slug>`（如 `chore/setup-ci-pr-workflow`）

## 3. 执行 AI 标准提交流程
1. 同步主干并切分支：`git checkout main && git pull && git checkout -b fix/<slug>`
   - 当前仓库默认分支实际为 `master`；执行时以 `git remote show origin` 的 `HEAD branch` 为准。
2. 改代码 + 补单测，本地先跑：`uv run wqb state check-constitution && uv run pytest -q`
3. 提交并推送分支：`git push -u origin fix/<slug>`
4. 提 PR（若本机已装 GitHub CLI）：
   `gh pr create --base main --title "<标题>" --body "Closes #<id>\n\n<3行改动摘要>"`
   （未装 `gh` 时直接输出分支名与 PR 链接供人工一键创建）

## 4. 合并与版本管理
- **合并方式**：CI 全绿 + 人工扫完 Diff 后，统一使用 **Squash and merge**，合并后自动删除源分支。
- **版本里程碑（Milestone）**：按迭代建 Milestone（如 `v0.3.0-实盘稳定版`），所有待办 Issue 挂入该 Milestone。
- **打 Tag 发版**：Milestone 下 Issue 清零时，在 `main` 打稳定基线 Tag：
  `git tag -a v0.3.0 -m "实盘稳定封版" && git push origin v0.3.0`
- **紧急回滚**：若某次合入引入实盘回归，直接在 GitHub 对应 PR 页面点击 **Revert** 生成回滚 PR，不手工 `reset --hard`。
