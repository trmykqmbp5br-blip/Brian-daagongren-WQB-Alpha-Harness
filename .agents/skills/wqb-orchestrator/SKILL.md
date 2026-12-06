---
name: wqb-orchestrator
description: Unique entry point for resuming a WQB alpha-mining campaign. Activate at session start or when the user asks to recover/continue. Verifies CURRENT.json SHA256 and emits the continuation point only.
---

# Orchestrator — 唯一开工入口

## 触发条件
- 会话开始 / 用户要求恢复上一役 / 交接续跑。

## 输入契约
- `campaigns/<id>/CURRENT.json`（≤20KB + SHA256）。
- `campaigns/<id>/alpha-index.tsv`（单行索引）。

## 核心命令
```bash
uv run wqb brief                                            # 一条命令拿全部上下文（宪法/campaign/槽位/KB/新鲜度）
uv run wqb state check-constitution
uv run wqb state verify-current --campaign campaigns/<id>    # 校验 SHA256 后再续跑
```
- SHA256 不匹配 → fail-closed，不按旧快照续跑。
- 只读索引行与快照，绝不把大 JSON / 逐日 PnL 读进上下文。
- 存在多个活跃赛道且未传 `--campaign`：`brief` 打印 `campaign_ambiguous=1 candidates=...`，
  绝不猜最新那个；`precheck --mode explore|repair|diagnose|robust` 缺 `--campaign` 直接 exit 2。

## 路由分支
- 单赛道：直接续跑原 `campaigns/<id>/`，按 §0.1 自主推进到 `wqb review` 六维全绿。
- 多赛道（`>=2`）：主会话为顶层调度者，为每条赛道初始化独立 `campaigns/<track_id>/`，
  每条赛道独立 `budget.max_legs`（不再均分），并行派生独立子代理跑完单赛道内环；主会话只汇总最终表，不亲自调 `wqb sim`。

## 证死硬规矩（主控独占，先代码后判死）
- **严禁采信矿工口头证死**：矿工只能报 `pivot_axis` / `exhaustion_audit_needed`，无权宣布数据集/机制不存在。
- 凡准备弃用数据集，必须先跑 `uv run wqb state check-dead-readiness --campaign <dir>`（磁盘真实 sample_n/themes/neuts/gaps）+ `uv run wqb skeptic --mode exhaustion`。
- 只要代码报 `gaps` 非空，一律按 L2 换轴（pivot_axis）或修闸门处理，绝不判死；`confirmed` 只能由人工 `wqb state confirm-dead` 翻 true。

## 收尾（主控串行独占，矿工不做）
1. 跨支线聚类 + 零额度预筛：先跑 `uv run wqb gate prune --campaigns <d1> <d2> ...`（`|corr| ≥ 0.90` 聚簇，每簇推最强冠军），再过 `pc-preflight` 并按 `rank_score` 从高到低排序。
2. 黑盒盲审前置：`uv run wqb skeptic --alpha-id <ID> --campaign <dir>`（exit 3 = 后端不可用，保持红灯）；盲审 PASS 后才花 ProdCorr 额度。
3. 串行 `gate prodcorr --live --lock-timeout 60`（三档处置 + 凑够即停）：
   - 代表 `PC < 0.70`（PPA 通道同时 `PPAC < 0.50`）→ 锁定代表进后续流程，同簇其余成员直接弃用。
   - 代表 `PC ≥ 0.80` → 整簇判死，不补测。
   - 代表 `PC ∈ [0.70, 0.79]` 且当日未凑够目标（4 个）→ 从该簇挑 **1 个与代表相关性最低**（窗口或中性化差异最大）的成员补测 1 次 PC；仍不过则整簇放弃。
   - **凑够即停**：凑够当日提交目标立即收手；超时 exit `75` `PRODCORR_LOCK_BUSY` 记录 `retry_after_s` 延后重试，绝不判 `REJECT`。
   - **PPA 放行例外**：`end-gate` 为 `UNKNOWN` 且 `unknown_sources == ["ppa_unconfirmed"]` 时允许继续跑 `gate prodcorr --channel PPA --live`（自动触发 `power-pool` 并刷新 `/alphas/{id}`）。
4. 串行回写知识库：`wqb state kb-append ...`（矿工只写本战役 `session_summary.md`）。

## 退出条件
给出：接续点、已证死方向、下一批 8 式计划（模板≤50%（AST 骨架实测） + 原创/空桶≥4 + AST 多样性硬门）。

## REJECT
- 跳过开工闸 / 快照校验失败仍续跑 / 读入原始 JSON 正文 / 多赛道下凭 mtime 猜 campaign。

## Miner Dispatch Card（派发矿工必填，≤2KB）
```yaml
Role:     读 .agents/MINER_AGENT.md（禁读根 AGENTS.md）；执行前缀注入 WQB_AGENT_ROLE=miner（PowerShell: $env:WQB_AGENT_ROLE="miner"）
campaign: campaigns/<track_id>        # 唯一可写目录
target:   {region: <R>, universe: <U>, delay: <D>, channel: <RA|ATOM|PPA>}
hypothesis: <一句话经济机制 + 限定数据集/字段族，与其他分支互斥>
budget:   {discovery: 400, audit: 80, diagnose_per_seed: 8, repair_per_seed: 16}
known_frozen_dead: <与本赛道直接相关的 1-3 条摘要，不贴全表>
stop_and_return: 达 MINER_AGENT.md §3 任一终态即交回 YAML 交卷单
```
- 派发前确认该 `campaigns/<track_id>/` 的 `CURRENT.json` 与 `max_legs` 独立初始化（不均分）。
- **单层派发**：矿工严禁再派生；并发由 `SimSlotSemaphore` + 429 控制器排队，不写死矿工数。
