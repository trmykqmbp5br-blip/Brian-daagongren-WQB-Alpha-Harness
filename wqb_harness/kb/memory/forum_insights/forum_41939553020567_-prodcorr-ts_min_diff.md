---
title: "分享一个降低ProdCorr的经历 — 改ts_min_diff窗口"
type: forum_insight
permalink: memory/forum_insights/forum_41939553020567_-prodcorr-ts_min_diff
item_id: 41939553020567
votes: 0
tags: [forum, high_turnover, low_sharpe, self_correlation, low_margin]
---

# 分享一个降低ProdCorr的经历 — 改ts_min_diff窗口

## Observations
- [summary] 最近遇到一个alpha，STATISTICAL中性化下Sharpe=2.12但ProdCorr>0.7。

原表达式：
group_rank(ts_min_diff(ts_rank(ts_backfill(mdl38_v14_rel_val_global_rk,126),5),126),group_cartesian_product(exchange,sector))

尝试的过程：

1. 先换中性化 STATISTICAL→INDUSTRY/SUBINDUSTRY — ProdCorr反而更高了。说明这个alpha的原STATISTICAL已经是去拥挤的选择，换行业中性化反而更靠近现有集群。

2. 改表达式本身 — 缩短ts_min_diff窗口126→63：
group_rank(ts_min_diff(ts_rank(ts_backfill(mdl38_v14_rel_val_global_rk,126),5),63),group_cartesian_product(exchange,sector))
结果：Sharpe 2.12→2.16（不降反升），ProdCorr降到0.7以下。

3. 进一步组合优化 diff63+rank10：
group_rank(ts_min_diff(ts_rank(ts_backfill(mdl38_v14_rel_val_global_rk,126),10),63),group_cartesian_product(exchange,sector))
Sharpe=2.06，Turnover从0.26降到0.19，margin从5.1bp升到6.1bp。

教训：遇到ProdCorr>0.7，先试缩短ts_min_diff/temporal窗口而不是换中性化。信号的时间尺度改动能有效改变相关性结构。

欢迎交流。
- [code_template] `group_rank(ts_min_diff(ts_rank(ts_backfill(mdl38_v14_rel_val_global_rk,126),5),126),group_cartesian_product(exchange,sector))`
- [code_template] `group_rank(ts_min_diff(ts_rank(ts_backfill(mdl38_v14_rel_val_global_rk,126),5),63),group_cartesian_product(exchange,sector))`
- [code_template] `group_rank(ts_min_diff(ts_rank(ts_backfill(mdl38_v14_rel_val_global_rk,126),10),63),group_cartesian_product(exchange,sector))`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
