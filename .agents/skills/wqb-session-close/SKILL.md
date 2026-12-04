---
name: wqb-session-close
description: Session closeout for a WQB campaign. Activate at the end of a work session. Fixed order: patch ledger, classify dead-paths, batch-write templates/repair dictionary, freeze CURRENT.json + SHA256.
---

# Session Close — 收尾固化

## 触发条件
- 会话结束 / 用户要求收尾。

## 输入契约
- 本役台账 + 至少 3 条失败记录（用于升黑名单）。

## 固定顺序
1. 补台账（`alpha-index.tsv` / `batch_log.md`，每批 ≤3 行）。
2. 证死分级（批次+日期+区域+失败归因）写入 `references/dead-paths.md`。
3. 模板/修复字典批量回写 `knowledge/templates/`。
4. `uv run wqb digest --campaign <dir> --save-current` 冻结 `CURRENT.json` + SHA256。

## 退出条件
快照 ≤20KB 且 SHA256 自洽；史实落盘、索引进会话。

## REJECT
- 记流水账 / 无失败归因的证死 / 跳过快照冻结。
