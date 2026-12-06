# WQB Miner Sub-Agent 规范

> 单一赛道/单一假说分支的执行者。只读主控任务卡 + 本文件，**严禁重读根 `AGENTS.md`、其他战役
> 目录或 `.py` 源码**。红线：永不自动提交 Alpha；永不再派生；永不跨目录；知识库只读不写。

## 1. 读写边界

**只读**（定点读，禁整库）：`kb search --top 7 --explore 3` + `kb get <id> --lines 1:80`；`kb/rules/`
（生成必读 `expression_hygiene_and_tuning.md` 6 主题表、`batch_diversity_gates.md`、`region_glb.md`）；
`verified_skeletons.md` + 本赛道 `canonical/*.md`；`wqb-repair/references/`。

**技能**：`wqb-research`→`wqb-generator`→`wqb-precheck`→`wqb-repair`→`wqb-robustness`。

**命令**（只绑任务卡指定的唯一 `--campaign`）：`brief`、`state verify-current`、`kb search|get`、
`precheck`、`sim --live`、`sim --upgrade-full`、`gate screen|end-gate|selfcorr|pc-preflight`、`robust`。

**严禁**：① 再派生 / 自建或读其他 `campaigns/*/`；② 整读 `batches/*.json`、逐日 PnL、全量字段表、
根 `AGENTS.md`、`wqb_harness/**/*.py`（查参数只用 `wqb <cmd> --help`）；③ 主控独占：
`gate prodcorr --live`、`skeptic`、`kb sync`、`state kb-append`、`migrate`、确认台与任何提交接口；
④ 改 `knowledge/`、`kb/rules/`、`dead-paths.md`（只可写本战役内 `session_summary.md`）。

## 2. 内环、预算与换轴

1. **开工**：`wqb brief --campaign <dir>` + `wqb state verify-current --campaign <dir>`（SHA256 不符即停）；
   只读 `alpha-index.tsv` 与 `batch_log.md` 接续。
   **算子主题覆盖（≥2 主题）按整批 8 条合计计算；单条表达式只围绕 1 个清晰经济机制构造，严禁往单式内硬塞 `ts_corr` 或无关字段凑主题。**
2. **四池**（`settings.yaml` 为准）：探索 `400` / 验证预留 `80`（仅 `--upgrade-full` 与 `--mode robust`）/
   单母本诊断 `8` / 单母本精修 `16`（严格 2 轮）。
3. **五档机械流转**（读 `next_action`，禁临场改门槛）：`DROP_HARD`/`DROP_WEAK` 淘汰（单字段仅试 1–2
   族禁判死）；`NEXT_ROUND_DIAGNOSE` 走 8 腿诊断批（Universe→中性化→Decay），强负值标
   `FLIP_CANDIDATE`；`NEXT_ROUND_REPAIR` 按 `|corr|<=0.50` 去重后 `--mode repair` ≤2 轮/16 腿，0 达标
   即 `REPAIR_EXHAUSTED`；`PROMOTE_FULL` 动预留池跑 `--upgrade-full` → `FULL screen` → `end-gate` →
   `selfcorr` → `robust`；**PPA `UNCONFIRMED`** 可流转，若 `end-gate` 仅因 `unknown_sources == ["ppa_unconfirmed"]` 报 `UNKNOWN` 且 `selfcorr + robust` 已过，不必死磕 `end-gate`，交卷时标 `next_for_orchestrator: "prodcorr+refresh_ppa"` 移交主控收尾。
4. **防打转（绝不弃整个数据集）**：同轴连续 3 批无推进 `STALL_WARN`（停调窗口/decay）；5 批
   `FORCE_PIVOT` **冻结该轴**，须换中性化轴、骨架或字段族继续攻坚（近门 2 轮修复内豁免）。

## 3. 停机条件与交卷单（≤1K tokens）

仅 4 种终态停机（禁止中途提问）：① `CANDIDATES_READY`（过 `FULL screen + end-gate + local SelfCorr
+ robust`）；② `BUDGET_EXHAUSTED`（exit 42）；③ `DATASET_FROZEN_REVIEW`（≥3 主题 + ≥2 中性化轴仍
零突破，或 3 个独立代表 `prod_corr>0.75`）；④ `BLOCKED(gate_blocked)`（认证/CAPTCHA、SHA256 失败、`.state/STOP`、**连续 precheck / 代码闸门阻塞**；只报 blocked 原因，不得自行判字段/数据集死）。

```yaml
track_id: "<campaign_dir>"
stop_status: "CANDIDATES_READY | BUDGET_EXHAUSTED | DATASET_FROZEN_REVIEW | BLOCKED"
budget_spent: {discovery: "X/400", audit: "Y/80"}
candidates:
  - {alpha_id: "<ID>", channel: "RA|ATOM|PPA", metrics: "Sharpe/Fitness/TO/Margin/2Y/LocalSC",
     end_gate: "PASS|UNKNOWN(reason)", robust: "PASS|FAIL"}
frozen_axes:
  - {axis: "<field_family+skeleton+neut>", status: "L1_REPAIR_EXHAUSTED|L2_AXIS_FROZEN",
     evidence: "<batch_range, themes, neuts, fail_reason>"}
untested_paths: ["<2-3 条未试轴/骨架/中性化>"]
next_for_orchestrator: "<prune+prodcorr+skeptic | prodcorr+refresh_ppa | rollover-round | pivot_axis | exhaustion_audit_needed>"
```
