# WQB Alpha Harness — Refactor Blueprint (Gap 1 · 架构净身)

> 本文件是《WQB Alpha Harness 五大缺口改造方案》缺口一（架构净身）的定版落地蓝图，
> 与根目录 `AGENTS.md` 共同构成唯一事实源。后续所有代码改动须符合以下分层契约。

## 1. 单一事实源与分层契约

- **根 `AGENTS.md`**：唯一宪法（≤18,432 B）。任何其它 `AGENTS.md` 或 `SKILL.md` 均为野生副本，
  `wqb state check-constitution` 全仓 `rglob` 递归扫描，除 `docs/archive/**` 归档区外一律 FAIL。
- **9 个 `.agents/skills/<name>/SKILL.md`**：唯一合法技能定义（各 ≤100 行），按赛道路由加载。
- **`wqb_harness/core/`**：无状态纯函数底座（AST 自愈、表达式闸门、算子压缩、gates、corr 策略、KB）。
  规则只在 core 定义一次；顶层模块不得复制算子上限、Failed 判定等阈值逻辑。
- **顶层门面（Facade）**：`ast_sandbox.py` / `quality_gate.py` / `confirmation_desk.py` 等只负责组合 core 原语、
  接 `.state/` 缓存、输出结构化 TSV/JSON。

## 2. 不可跳闸门（与 AGENTS.md §2 对齐）

1. 开工闸：`wqb state check-constitution`（递归扫描 AGENTS.md + SKILL.md）。
2. 预检闸：`wqb precheck --mode explore|repair` 签发一次性 `precheck_ok` 令牌。
3. 回测闸：`wqb sim` 强制验签令牌，失败 fail-closed。
4. 质量闸：`wqb gate screen|prune|end-gate|selfcorr|prodcorr` 全部复用 core 判定。
5. 出口闸：`wqb-skeptic-gate` 裁决 PROCEED；PENDING 一律 REJECT。
6. 提交闸：仅 Web 人工确认台点击后由 `alpha_submitter.py` 执行并回读确权。

## 3. 单一提交入口（硬红线）

- 唯一提交函数：`wqb_harness/pipelines/alpha_submitter.py::submit_authorized_alphas`。
- 任何无人值守模块（`cli.py` / `sim_runner.py` / `daemon_scheduler.py` / `migrate.py`）引用提交函数即视为回归，
  由 CI 静态扫描断言拦截。Web 确认台是唯一人工触发出口。

## 4. 工作区卫生

- `wqb_v2/`、`notebooklm/`、`*.zip`、`.state/`、`campaigns/*/batches/` 等本地产物已加入 `.gitignore`，
  永不提交；历史副本归档至 `docs/archive/`。
- Gap 1 验收：`uv run wqb state check-constitution` 必须 0 wild 命中。
