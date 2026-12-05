# 批级多样性闸门（explore 模式）

> 本文件解释 `wqb precheck --mode explore` 会拦下的**批级**（非单式）规则。
> 这些规则只看整批的分布，单条表达式全部合法也可能整批被拒。
> 阈值以 `wqb_harness/config/settings.yaml -> expression_gate` 为唯一权威源。

## 1. 主题覆盖（`precheck_explore_min_distinct_themes`，默认 2）

一批探索必须覆盖 **>= N 个不同主题**（批内 >= 4 条时才生效；< 4 条只需 1 个）。
"主题" = 表达式**实际用到的算子**所属的算子族，判定走 AST，不看注释、不看 `dataset_id`、
也不看任何手写的 `theme` / `hypothesis` 字段。

| 主题 | 算子族（任一命中即计该主题） |
| :--- | :--- |
| `A_conditional_freeze` | `trade_when` `keep` `if_else` `nan_mask` |
| `B_denoise_backfill` | `ts_backfill` `group_backfill` `filter` `hump` `hump_decay` `jump_decay` `kth_element` `last_diff_value` `days_from_last_change` |
| `C_tail_truncation` | `winsorize` `quantile` `ts_quantile` `normalize` `bucket` `clamp` `truncate` `tail` `left_tail` `right_tail` `nan_out` `pasteurize` `purify` `replace` |
| `D_orthogonal_projection` | `group_neutralize` `group_multi_regression` `group_vector_neut` `group_vector_proj` `multi_regression` `regression_neut` `regression_proj` `ts_regression` `ts_poly_regression` `ts_theilsen` `ts_vector_neut` `ts_vector_proj` `vector_neut` `vector_proj` |
| `E_correlation_structure` | `ts_corr` `ts_covariance` `ts_partial_corr` `ts_triple_corr` `ts_co_kurtosis` `ts_co_skewness` |
| `F_turnover_scale` | `scale` `scale_down` `ts_scale` `inst_pnl` `inst_tvr` `one_side` `rank_by_side` `ts_delta_limit` `ts_target_tvr_decay` `ts_target_tvr_delta_limit` `ts_target_tvr_hump` |

**常见踩坑**：一批全是 `ts_delta/ts_rank/rank/zscore` 这类"裸时序 + 排名"，一个主题都不命中
（这些算子不在任何主题族里），于是覆盖数 = 0。正确做法不是绕过闸门，而是让至少 2 条腿
各自带一个**主题族算子**，例如一条加 `trade_when`（A）+ 一条加 `group_neutralize`（D）。

## 2. 桶占比（`precheck_explore_max_bucket_share`，默认 0.50）

同一 `expression_shape` 桶（形如 `1f/ts/raw`、`2-3f/ts/xsec`）不得超过整批的 50%。
混批不同字段数与结构族即可满足。

## 3. 模板占比（`precheck_explore_max_template_ratio`，默认 0.50）

与 `knowledge/templates/verified_skeletons.md` 中的骨架相同（按**拓扑骨架**比对，
字段名与常数被归一化）的表达式不得超过 50%。

## 4. 非高频算子占比（`precheck_explore_min_non_frequent_ratio`，默认 0.30）

至少 30% 的表达式要含**非常见算子**（`FREQUENT_OPERATORS` 之外的算子）。
全是 `ts_sum/ts_mean/rank/zscore/winsorize/ts_backfill/add/subtract/multiply/divide` 的批会被拒。

## 5. 骨架复用与窗口洪水

- `precheck_explore_max_skeleton_reuse`（默认 4）：同一拓扑骨架在多批间累计复用上限，
  **按 dataset 跨 campaign 统计**（`.state/global_sim_fingerprints.sqlite` 的
  `dataset_topology_counts`）。
- `precheck_explore_max_same_skeleton`（默认 2）：同字段 + 同骨架只换窗口，单批最多 2 条。

## 6. 读到"ok=False 但没有任何 REJECT 行"时怎么办

那说明失败来自**批级**规则，`rejected` 计数为 0。用 `--json` 看 `batch_errors` 字段：

```bash
uv run wqb precheck --draft <draft> --mode explore --campaign <dir> --json
```

不要为了绕开批级规则去改 `--mode probe|repair`：那两个模式不检查上面这些规则，
会用错误的口径跑完真实配额。
