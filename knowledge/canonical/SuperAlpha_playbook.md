# SuperAlpha（SA）定版作战手册（canonical, ≤4KB）

> 来源：知识库 Post 43899890201111 / 39253260827543 / 36668058135959 / 45027857179415 / 38720223996439。

## 1. 核心认知：PC 来自成分池，提交即污染
- SA 的 `ProdCorr` 由 `selection` 决定的底层成分池主导，单改 `combo` 仅在 ±0.05 浮动。
- **提交 = 污染**：每提交 1 条 SA 进入生产池，同 band 同结构候选 PC 会从 ~0.29 飙至 `0.90+`，整条 PC 谷底上移 ~0.06。因此同一批同池候选交其一必废其余，**每次新任务必须重扫 `prod_correlation` 区间谷底**。
- **OS 质量警示**：`not(own)` SA 若未严格控成分池质量，OS 极易崩盘；`own` SA 依赖自有 Regular 池的高分散与高 VF（≥100 条启用，每日独立 1 个额度不占 Regular 4 个）。

## 2. 降 PC 杠杆排序（实测效力）
1. **错开被占 `prod_correlation` band**：最大单杠杆，每次避开近期已提交 SA 所在区间 1~2 档。
2. **收紧 `self_correlation`**：从 `0.30` 收至 `0.20` 可降 PC ~0.09；`0.20` 为甜点，低于 `0.18` Fitness 跌破 5。
3. **调短 `combo_a` 的 `nlength`**：`n126 / n140` 为常见低 PC 甜点；支持嵌套 `combo_a(normalize(alpha), nlength=126, mode='algo1')` 与外层 `ts_mean(..., 5)`。
4. **剔除拥挤类别**：`not(in(datacategories,"pv"))`（Gold 必加）或 `not(in(datacategories,"analyst")) && not(in(datacategories,"model"))`（最高降 PC 0.058，注意控制 Fitness 损耗）。

## 3. 两种主力配方
- **JPN 553 配方（`not(own)` 唯一实测稳定双 5 且 PC<0.3）**：
  - `JPN / TOP1600 / D1 / STATISTICAL / decay=6~8 / trunc=0.08 / selectionLimit=300 / maxTrade=ON / nanHandling=ON`
  - `selection`: `not(own) && (prod_correlation<0.50 && prod_correlation>0.44) && (operator_count<7 && operator_count>2) && (self_correlation<0.20 && self_correlation>0.05) && not(in(datacategories,"analyst")) && not(in(datacategories,"model"))`
  - `combo`: `combo_a(normalize(alpha), nlength=126, mode='algo1')`
- **Gold 自有池配方（`own`，组件数 ≥10 优先 ≥30）**：
  - 硬过滤：`!in(datacategories,'pv') && (prod_correlation<0.30) && (turnover>0.04 && turnover<0.25) && (color!='RED')`
  - 软权重：`* (1 - prod_correlation)**2 * (1 - self_correlation)`（PC 偏高时指数升至 `**3`）
  - 组合：`combo_a(alpha, nlength=250, mode='algo1')`；若卡 Ladder 改多尺度 `scale(w40)+scale(w160)+scale(w252)`。

## 4. API 与合规红线
- `selection` 合法字段：`prod_correlation / self_correlation / operator_count / turnover / author_sharpe / author_fitness / dataset_count / long_count / short_count / os_start_date / tags / decay / truncation / datacategories`；**严禁写入 `returns/sharpe/fitness/universe/region/delay/neutralization`**。
- 硬约束：池内成分 ≥10、底层总算子 ≤8000、换手 2%~40%、禁止给组件负权重、提交须备双份三行式 Description（Selection + Combo）。
