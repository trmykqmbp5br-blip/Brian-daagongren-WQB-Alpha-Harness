---
title: WQB Alpha 修改与演化主决策树
type: decision_tree
permalink: decision-trees/master-decision-tree
source: QuantML-Research/wq-alpha-research (Conflict-Arbitrated Local Edition)
---

# WQB Alpha 修改与演化主决策树

> 本决策树源自开源项目 `QuantML-Research/wq-alpha-research`，已剔除所有自动提交代码并与本底座 6 项风控仲裁规则对齐。你可以直接在本地编辑器、Obsidian 或 Web 控制台【决策树与知识库】页面修改任意分支，修改后对后续优化立即生效。

---

## 1. 全局前置纪律（硬边界）

- **相关性永远基于日增量收益（`.diff()`）计算**：严禁使用累计 PnL 计算相关性（累计曲线自带趋势，会将无关信号虚假夸大至 `> 0.90`）。
- **ATOM 单数据集锁（默认开启）**：单数据集因子免测严苛的 `IS_LADDER_SHARPE`（主要考核近 2Y Sharpe）。在 `atom_single_dataset_lock=true` 期间，严禁混入跨数据集字段；仅在单数据集无法救活、手动开启深水融合模式时才允许跨数据集混搭。
- **分段算子数与微调门控**：
  - 裸信号与 Tier 0–2 阶段：`operatorCount <= 8`；症状手术与融合阶段：放宽至 `operatorCount <= 12`。
  - 母本未达 `Sharpe > 1.40` 且 `Fitness > 0.90` 前（Stage A），严禁纯改窗口数字微调，必须做算子结构升级。
- **强负信号不丢弃**：若 `Sharpe <= -1.20` 且 `Fitness <= -0.50` 且无权重/单位硬伤，直接用 `reverse(expr)` 翻转测试。

---

## 2. 按数据类型起手式（Stage 0 -> Tier 1）

| 数据集类别 | 黄金起手骨架 | 推荐初始 Decay | 初筛 Neutralization | 降相关高阶 Neutralization |
| :--- | :--- | :--- | :--- | :--- |
| **Fundamental（基本面）** | `group_rank(ts_rank(a / b, 126), subindustry)` | `0` – `6` | `SUBINDUSTRY` | `REVERSION_AND_MOMENTUM` / `STATISTICAL` |
| **Analyst（一致预期）** | `group_rank(ts_rank(est_field / close, 126), industry)` | `0` – `6` | `INDUSTRY` / `SUBINDUSTRY` | `CROWDING` / `STATISTICAL` |
| **PV / Technical（价量）** | `hump(ts_decay_linear(signal, 15), hump=0.01)` | `10` – `30` | `SUBINDUSTRY` | `REVERSION_AND_MOMENTUM` / `FAST` |
| **Sentiment / News（情绪新闻）** | `group_zscore(ts_mean(ts_backfill(x, 20), 10), industry)` | `4` – `12` | `INDUSTRY` | `STATISTICAL` |

---

## 3. 按报错症状修改决策树（Symptom -> Action）

```
高潜母本（Sharpe >= 0.80 但未过终审）
 ├── [[HIGH_TURNOVER]]（Turnover >= 40% 或 20%~40% 拖累 Fitness）
 │    ├── 动作 1：外层套 `ts_decay_linear({x}, 10)` 或调高 settings.decay (6 -> 12 -> 21)
 │    ├── 动作 2：套 `hump({x}, hump=0.01)` 或 `ts_target_tvr_decay({x}, lambda_min=0, lambda_max=1, target_tvr=0.1)`
 │    └── 动作 3：用 `trade_when(condition, {x}, -1)` 仅在显著变化时调仓
 │
 ├── [[LOW_FITNESS]]（Sharpe 尚可但 Returns/Turnover 比值不足）
 │    ├── 根因 A（换手偏高 > 20%）：按 [[HIGH_TURNOVER]] 压换手提 Fitness
 │    └── 根因 B（Margin / Returns 偏薄）：拉长时序窗口（21 -> 63 -> 126）或改用 `group_zscore(winsorize({x}, std=3), subindustry)` 保留尾部有效幅度
 │
 ├── [[LOW_SUB_UNIVERSE_SHARPE]] / [[LOW_ROBUST_UNIVERSE_SHARPE]]（小票依赖）
 │    ├── 动作 1：先 `winsorize({x}, std=3)` 再 `group_rank(..., subindustry)` 消除小市值极端值主导
 │    ├── 动作 2：检查是否隐式做多了小市值（如除以未归一化的市值/资产），改用同量纲比率
 │    └── 动作 3：对稀疏字段先套 `group_backfill({x}, industry, 63)` 补齐大中盘覆盖
 │
 ├── [[CONCENTRATED_WEIGHT]]（单股权重 > 10% 告警）
 │    ├── 动作 1：外层强制套 `rank({x})` 或 `group_rank({x}, industry)` 均匀化截面权重
 │    ├── 动作 2：收紧 `settings.truncation`（0.08 -> 0.05 -> 0.03）
 │    └── 动作 3：对缺失过多的原始字段加 `ts_backfill({x}, 63)` 扩大持仓股票数
 │
 ├── [[LOW_2Y_SHARPE]]（全样本高但近两年衰减）
 │    ├── 动作 1：用滚动自适应标准化 `winsorize(ts_zscore({x}, 63), std=4)` 替代静态差值
 │    └── 动作 2：将固定长窗口拆为短长动量差 `ts_rank({x}, 21) - ts_rank({x}, 126)` 适应体制切换
 │
 └── [[SELF_CORRELATION]]（本地日收益相关 > 0.60，或 seen 字段 > 0.40）
      ├── 动作 1：切换高阶风险中性化（如 USA 切 `CROWDING` / `STATISTICAL` / `REVERSION_AND_MOMENTUM`）
      ├── 动作 2：用同数据集正交伴随字段做 `vector_neut({x}, companion_field)` 剥离共性暴露
      └── 铁律：单纯微调窗口（如 20 改 30）无法真正降低相关性，必须换信号构造维度或数据源！
```

---

## 4. 经验沉淀晋升规则

- **单母本突破（1/2 复现）**：记入 `kb/playbooks/` 局部剧本与 `kb/memory/candidates/` 待复现池。
- **跨母本验证（>= 2 个不同母本复现正向 Delta Gate）**：自动编译写入 `kb/memory/verified/` 双向链接笔记，并晋升入 `SYMPTOM_PRESCRIPTIONS.md` 核心处方库。
- **证伪拉黑**：仅当母本 `Sharpe >= 1.0` 时失败才计入连败；跨 `>= 2` 母本累计 5 次失败自动入 `kb/blockers/`。
