---
name: wqb-robustness
description: Two-stage pre-PC robustness audit (end gate + zero-quota torture test before spending ProdCorr). Activate before ProdCorr after an alpha passes the quality funnel.
---

# Robustness — 两段式稳健审计

## 触发条件
- PC 前零额度上刑压测（end-gate → selfcorr → robust → skeptic → prodcorr --live 之前的全部关卡）。

## 输入契约
- 已过 quality funnel 的 SimResult + 原始表达式；`gate pc-preflight` 另需 OS PnL 与 PC 曲线参考 JSON。

## 核心命令（均为 cli.py 实存）
```bash
# 阶段 1：PC 前，零平台额度前置（末端分段 + 聚类 + 三角不等式下限）
uv run wqb gate end-gate --input sim.json --channel RA --campaign campaigns/<id>
uv run wqb gate pc-preflight --input sim.json --os-pnls pnls.json --prod-corr-reference curves.json --channel RA --campaign campaigns/<id>
# 阶段 2：PC 前零额度上刑压测（在花 ProdCorr 额度之前）
uv run wqb robust --alpha-id <ID> --expr "<expr>" --campaign campaigns/<id> --original-sharpe <S> --variant-sharpes variants.json
# 过闸后固化：更新阶梯计数器 + 沉淀有效骨架/结论（需 0-FAIL + PC<0.70）
uv run wqb state update-counters --campaign campaigns/<id> --dataset <ds> --record counter.json
uv run wqb state check-kb
uv run wqb state kb-append --target verified-skeletons --record skel.json
```
- 压测三件套：窗口 ±1 邻域 / 按当前 decay 自适应相对平台断崖（见 `robustness_audit.decay_grid_for`，慢频因子禁测 decay=0）/ rank+sign+winsorize(std=4)。
- 判定带 `evidence_rows` 与 `missing_count`，缺数据 UNKNOWN 不放行；`pc-preflight` verdict 非 PASS/SKIP_PC/PROCEED_PC 即 exit 1。

## 退出条件
`end-gate` 非 CLOSE、`pc-preflight` 放行、`robust` verdict=PASS；若沉淀知识则 `check-kb` exit 0。

## REJECT
- 近 2Y 衰减 / 邻域断崖 / rank-sign 留存 <0.5 / 缺证据仍 PASS。
