# 表达式卫生法、调参与降 PC

## 1. 卫生法（硬约束，`expression_gate` 会拦截）
- 禁止信号组合使用**常数权重**：`0.5*a + 0.5*b`；改用 `add(a,b)` 或 `rank` 后合成。
- 禁止 `+0.001` 之类的常数偏移“救 NaN”。
- 禁止裸 `VECTOR` 字段，必须先 `vec_*`（`vec_avg` / `vec_sum` / `vec_stddev` …）。
- `group_backfill` 单表达式 **<= 2**（再多会让单批跑到 20~30 分钟）。
- 单表达式算子总出现次数 <= 24、不同算子 <= 16（与 settings.yaml -> expression_gate 一致）。

## 2. 换手与 Fitness
- 降换手**优先用 `settings.decay`**（平滑仓位、不稀释当日信息、不占算子），
  目标换手 **15–25%**；不要在公式里套 `ts_mean`（会占算子并钝化信号）。
- Turnover **< 12.5%** 之后继续压换手不再改善 Fitness 分母，属于无效做功。

## 3. 慢信号的 2Y-Sharpe 跷跷板
- 慢信号遇到 `LOW_2Y_SHARPE` 时，先测 `maxTrade=OFF`（ASI 除外，ASI 必须 ON）。
- 仍然不行再动 `decay` / `truncation`，最后才换中性化。

## 4. 降 ProdCorr 的正确做法
- **单改窗口无效**。降 PC 靠改持仓构成：
  - `trade_when` / `if_else` 做条件切换；
  - 引入 60–90 天变化量（`ts_delta`、`ts_returns`）替换水平量；
  - 换中性化轴（`INDUSTRY` -> `SUBINDUSTRY` / `STATISTICAL`）；
  - `quantile(driver='gaussian')` 重排分布。
