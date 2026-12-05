---
title: DEU Model Payout & Orthogonality Playbook (VF / PC / OS)
type: playbook
region: DEU
category: model
updated: 2026-12-01
---

# DEU `model` 收益导向实战剧本（VF / PC / OS）

## 1. 账户与收益核心公式
- **Pyramid 红利**：`DEU / D1 / model` = **1.8x**，`DEU / D0 / model` = **1.9x**；当前账户 `DEU` OS 因子为 0，边际 OS 分散度贡献极大（对现有 40 个 USA OS 因子 `SelfCorr = 0.0`）。
- **Value Factor (VF) 核心**：3 个月滚动 OS 表现 × **跨经济学假说分散度** × 独特性（低 `ProdCorr` + 低 `SelfCorr`）。宁可提交 **5~8 个真正正交（两两 `SelfCorr <= 0.50`）、低 PC（`< 0.55`）、高 Margin（`20~40 bps`）** 的家族，也不要在同一家族堆砌微调变体。

## 2. 经实证的高杠杆结构武器（来自论坛 KB + DEU 实测）
1. **非对称乘法去拥挤**：`MAIN_SIGNAL * (1 - k * rank(ts_backfill(global_institutional_preference_rank, 63)))`（$k \in [0.7, 0.9]$），保留非拥挤股满权重、压零拥挤股。
2. **PC 降维双件套**：
   - 稀疏门控改变持仓集合：`trade_when(less(rank(crowding), 0.80), MAIN_SIGNAL, nan)` 或按 `days_since_last_report_3` / `arm_new_activity_flag_2` 门控。
   - 外层高斯分位重塑：`quantile(expr, driver='gaussian')`。
3. **DEU Core+Satellite**：`zscore(group_neutralize(winsorize(core, std=4), bucket(rank(cap), range='0.1,1,0.1'))) + 0.5 * zscore(group_rank(satellite, subindustry))` + **`FAST` 中性化**。
4. **ATOM 单数据集高 Margin 优势**：纯 `predictive_starmine` 因子免测严苛 `IS_LADDER_SHARPE`，实测 `Tvr 5.8%~7.4%`、`Mgn 31~39 bps`、`Sharpe 2.18~2.26`。

## 3. 工程效率与避坑铁律
- **速度红线**：严禁单表达式堆叠 5~6 个 `group_backfill(..., industry, 63)`（耗时 20~30 分钟/批）；改用 `ts_backfill(field, 63)` 或最多 1~2 个 `group_backfill`，单批稳定 ~2 分钟。
- **已证伪死区**：`DEU` 下 `model264`、`model53`、`model106`（未回填）、`model216_armrecommendationscore`（PC=0.7221）、`DEU D0` 混用 D1 字段。
- **轻量 AI + 重 Python 分工**：AI 只输出经济学假说 Spec，Python 负责 4 槽 Exact-4 批量回测、强负信号自动翻转、KB 降 PC 矩阵展开、300s 锁 ProdCorr 守护队列与 VF/PC/OS 一键排序。
