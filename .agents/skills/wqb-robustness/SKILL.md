---
name: wqb-robustness
description: Two-stage robustness audit (pre-PC end gate and post-PC torture test). Activate before spending ProdCorr quota and after an alpha passes the quality funnel.
---

# Robustness — 两段式稳健审计

## 触发条件
- PC 前末端健康闸 / PC 后上刑压测。

## 输入契约
- 已过 quality funnel 的 SimResult + 原始表达式。

## 核心命令
```bash
uv run wqb gate end-gate --input sim.json
uv run wqb robust --alpha-id <ID> --expr <expr> --campaign <dir> --original-sharpe <S>
```
- 三件套：窗口 ±1 邻域 / decay 0,3,9,20 断崖 / rank+sign+winsorize(std=4)。
- 判定带 `evidence_rows` 与 `missing_count`，缺数据 UNKNOWN 不放行。

## 退出条件
`end-gate` 非 CLOSE 且 `robust` verdict 非 REJECT。

## REJECT
- 近 2Y 衰减 / 邻域断崖 / rank-sign 留存 <0.5 / 缺证据仍 PASS。
