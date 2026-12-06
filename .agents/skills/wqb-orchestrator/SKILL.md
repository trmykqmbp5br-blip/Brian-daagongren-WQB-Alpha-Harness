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

## 收尾（主控串行独占，矿工不做）
1. 跨支线聚类：`uv run wqb gate prune --campaigns <d1> <d2> ...`（|corr|≥0.90 同簇只留最强冠军）。聚簇后先过 `gate pc-preflight`，再按 `rank_score` 从高到低排序，只从顶部取候选。
2. 串行 `gate prodcorr --live --lock-timeout 60`：超时 exit `75` `PRODCORR_LOCK_BUSY` →
   记录 `retry_after_s` 后延后重试，**绝不当成 REJECT**，也绝不把矿工挂起等锁。凑够当日提交目标（4–6 条且彼此本地互相关 < 0.50）即停，**严禁**把剩余备选全量刷完。
3. 黑盒盲审：`uv run wqb skeptic --alpha-id <ID> --campaign <dir>`（exit 3 = 后端不可用，保持红灯）。
4. 串行回写知识库：`wqb state kb-append ...`（矿工只写本战役 `session_summary.md`）。

## 退出条件
给出：接续点、已证死方向、下一批 8 式计划（模板≤50%（AST 骨架实测） + 原创/空桶≥4 + AST 多样性硬门）。

## REJECT
- 跳过开工闸 / 快照校验失败仍续跑 / 读入原始 JSON 正文 / 多赛道下凭 mtime 猜 campaign。

## Miner Dispatch Card（派发矿工必填，≤2KB）
```yaml
Role:     读 .agents/MINER_AGENT.md（禁读根 AGENTS.md）
campaign: campaigns/<track_id>        # 唯一可写目录
target:   {region: <R>, universe: <U>, delay: <D>, channel: <RA|ATOM|PPA>}
hypothesis: <一句话经济机制 + 限定数据集/字段族，与其他分支互斥>
budget:   {discovery: 400, audit: 80, diagnose_per_seed: 8, repair_per_seed: 16}
known_frozen_dead: <与本赛道直接相关的 1-3 条摘要，不贴全表>
stop_and_return: 达 MINER_AGENT.md §3 任一终态即交回 YAML 交卷单
```
- 派发前确认该 `campaigns/<track_id>/` 的 `CURRENT.json` 与 `max_legs` 独立初始化（不均分）。
- **单层派发**：矿工严禁再派生；并发由 `SimSlotSemaphore` + 429 控制器排队，不写死矿工数。
