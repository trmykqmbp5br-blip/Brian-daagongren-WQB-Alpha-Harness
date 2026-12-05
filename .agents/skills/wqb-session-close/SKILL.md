---
name: wqb-session-close
description: Session closeout for a WQB campaign. Activate at the end of a work session. Fixed order: patch ledger, classify dead-paths, batch-write templates/repair dictionary, freeze CURRENT.json + SHA256.
---

# Session Close — 收尾固化

## 触发条件
- 会话结束 / 用户要求收尾。

## 输入契约
- 本役台账 + 至少 3 条失败记录（用于升黑名单）；`state kb-append` / `state update-counters` 的 `--record` 为结构化 JSON 文件。

## 固定顺序（命令均取自 cli.py / state_gov.py）
1. 补台账（`campaigns/<id>/alpha-index.tsv` / `campaigns/<id>/batch_log.md`，每批 ≤3 行）：`uv run wqb digest --campaign campaigns/<id>`（可加 `--update-priors`）。
2. 证死分级（批次+日期+区域+失败归因）写入 `.agents/skills/wqb-repair/references/dead-paths.md`：
   `uv run wqb state kb-append --target dead-paths --record dead.json`（record 必含 `batch_id/fail_label/fail_basis/sample_n`；`TECH_FAIL` 物理拒收）。
3. 模板/修复字典回写：`uv run wqb state kb-append --target verified-skeletons --record skel.json` 或 `--target canonical --record canon.json`（record 必含 `alpha_id` + `campaign_dir`，且人工确认台 `submit_enabled == True`；0-FAIL + PC<0.70 为准入门槛，仅 `--human-review <id>` 不足以放行；禁 hit_count 类遥测）。
4. 更新阶梯逃生计数器：`uv run wqb state update-counters --campaign campaigns/<id> --dataset <ds> --record counter.json`（record 含 `checks/full_sharpe_ok/two_year_sharpe/full_gate_passed/leg_count`；自动重算 SHA256）。
5. 知识布局硬闸：`uv run wqb state check-kb`（canonical ≤4KB + 必备资产，缺一 FAIL）。
6. 冻结：`uv run wqb digest --campaign campaigns/<id> --save-current` 写 `CURRENT.json` + SHA256，再用 `uv run wqb state verify-current --campaign campaigns/<id>` 复核。

## 退出条件
`check-kb` exit 0、`verify-current` ok=True，快照 ≤20KB 且 SHA256 自洽；史实落盘、索引进会话。

## REJECT
- 记流水账 / 无失败归因的证死 / 跳过 check-kb 或快照冻结 / 用 TECH_FAIL 充证死。
