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

## 4. 降 ProdCorr 的分档纪律（换数据集 ≫ 换冷门字段 ≫ 改持仓结构 ≫ 调参数）
- **单改窗口无效**；且禁止盲目拉重中性化到 `STATISTICAL`（成功率 ~22% 且严重恶化 OS 衰减，见 `PC-DEAD-02`）。
- 严格按 `wqb gate prodcorr` 返回的 `pc_action` 分档处置：
  - **`0.70–0.75`（贴线）**：允许改数学运算、`trade_when`/`if_else` 门控、60–90 天 `ts_delta(x, d)`（或 `ts_delta(x, d) / abs(ts_delay(x, d))`）或 `quantile(driver='gaussian')` 微调，或在当日缺名额时同簇补测 1 个相关性最低备胎。
  - **`0.75–0.85`（中度拥挤）**：先查字段 `alphaCount`；必须**换同库低 `alphaCount` 冷门字段 + 改结构**组合降相关（`>= 0.80` 整簇不补测）。
  - **`>= 0.85`（高度饱和）**：禁止套处方硬修，直接放弃该字段方向，换 virgin 数据集或换市场。

## 5. 探索批的 6 个算子主题族（`--mode explore` 硬门）

`precheck --mode explore` 要求**一批至少覆盖 2 个主题族**（批大小 <4 时只要 1 个）。
主题族按**用到的算子**判定，与字段、与经济逻辑都无关——一条表达式命中族内任一算子即算覆盖该族。

| 族 | 代表算子（全量见 `core/optimization_guard.py:THEME_OPERATORS`） |
| :--- | :--- |
| `A_conditional_freeze` | `trade_when`、`if_else`、`keep`、`nan_mask` |
| `B_denoise_backfill` | `ts_backfill`、`group_backfill`、`hump`、`hump_decay`、`jump_decay`、`filter`、`kth_element`、`last_diff_value`、`days_from_last_change` |
| `C_tail_truncation` | `winsorize`、`quantile`、`ts_quantile`、`normalize`、`bucket`、`clamp`、`tail`、`left_tail`、`right_tail`、`truncate`、`purify`、`pasteurize`、`nan_out`、`replace` |
| `D_orthogonal_projection` | `group_neutralize`、`vector_neut`、`vector_proj`、`group_vector_neut`、`group_vector_proj`、`regression_neut`、`regression_proj`、`multi_regression`、`group_multi_regression`、`ts_regression`、`ts_poly_regression`、`ts_theilsen`、`ts_vector_neut`、`ts_vector_proj` |
| `E_correlation_structure` | `ts_corr`、`ts_covariance`、`ts_co_skewness`、`ts_co_kurtosis`、`ts_partial_corr`、`ts_triple_corr` |
| `F_turnover_scale` | `scale`、`scale_down`、`ts_scale`、`ts_delta_limit`、`ts_target_tvr_decay`、`ts_target_tvr_delta_limit`、`ts_target_tvr_hump`、`one_side`、`rank_by_side`、`inst_tvr`、`inst_pnl` |

**算子主题覆盖（≥2 主题）按整批 8 条合计计算；单条表达式只围绕 1 个清晰经济机制构造，严禁往单式内硬塞 `ts_corr` 或无关字段凑主题。禁止 `zscore`/`rank` 混加，禁止慢频财报与日频量价短窗（d<126）`ts_corr`。**

**最省事的写法**：一条表达式用 `trade_when`（A），另一条用 `ts_backfill` + `winsorize`（B+C），
第三条用 `group_neutralize`（D）——三族到手，其余 5 条随便发挥。

同批还有三条**不占主题**的硬门：模板骨架占比 ≤50%、单形态桶占比 ≤50%、
非常见算子表达式占比 ≥30%（阈值见 `settings.yaml -> expression_gate`）。
看到 `ok=False` 但没有任何 `REJECT #n` 行时，加 `--json` 看 `batch_errors`——批级拒绝现在
也会直接打印成 `BATCH-REJECT:` 行。

