---
title: "[Alpha灵感]二阶、三阶表达式扩增并不一定能提高Alpha的质量，并且[可能]对一阶表达式的参数鲁棒"
type: forum_insight
permalink: memory/forum_insights/forum_35772030835095_-alpha-alpha
item_id: 35772030835095
votes: 0
tags: [forum, high_turnover, low_fitness, low_2y_sharpe]
---

# [Alpha灵感]二阶、三阶表达式扩增并不一定能提高Alpha的质量，并且[可能]对一阶表达式的参数鲁棒

## Observations
- [summary] 在学习了培训的进阶课程之后，我学会了在不同数据集上大规模搜索一阶段alpha，然后挑选fitness较高的alpha进行二阶段和三阶段模板嵌套。近期在浏览已经成为顾问的大佬的帖子时，了解到互信号比较多的alpha实际上表现是不稳定地，因此反思了挑选alpha的思路，即是否应该引入更多的算子和数据还是应该耐心地调整单数据集因子的参数。

本帖子随便挑选了一个sharp比较低，但是fitness比较高的三阶以后的alpha：

`trade_when(ts_corr(close, volume, 20) > 0.5, trade_when(ts_std_dev(returns, 5) > ts_std_dev(returns, 20), group_zscore(group_zscore(ts_std_dev(winsorize(ts_backfill(rel_ret_part, 120), std=4), 66),densify(bucket(group_rank(cap, sector),range='0.1, 1, 0.1'))),densify(bucket(rank(cap), range='0.1, 1, 0.1'))), -1), -1)`

它的一阶表达式是:

`winsorize(ts_backfill(rel_ret_part, 120), std=3), 66)`

接下来，我通过逐渐简化alpha表达式进行对比，来说明复杂的模板不一定可以提高alpha的效果。

以下是我选择的三阶以后的alpha, 它的sharp在0.67:

同时，它的pnl曲线为：

可以看到，这个alpha在历史阶段没有明显下降，在近两年的时候整体的趋势是往上走的。turnover也比较低，但是return比较低。因此fitness比较高，但是sharp比较低的原因是alpha的return比较低拉低了fitness的数值。

为了提高alpha的表现，同时研究一阶表达式的参数对三阶模板的影响，首先我想到的是调整一阶部分的表达式，比如数据预处理。在我提供的表达式中，winsorize，ts_backfill这两个operator一个是用异常值截断另外一个是缺失值填补。其中，当winsorize的截断区间越大时，pnl过拟合的可能性越小，因此可能会提高alpha的表现。我认为ts_backfill是缺失值填补，因此和数据集平滑技巧有相似之处，因此不再探索。

将winsorize的参数从4调整到5后，我发现sharp从0.67降低到0.66。

与此同时，我将winsorize从4调整到3，sharp维持0.67保持不变。因此，我发现三阶以后的表达式可能对一阶表达式的参数鲁棒。从曲线中也可证实我的观点，winsorize设置为3，4，5的pnl曲线走势类似。

1. winsorize设置为3
2. winsorize为4
- [code_template] `trade_when(ts_corr(close, volume, 20) > 0.5, trade_when(ts_std_dev(returns, 5) > ts_std_dev(returns, 20)`
- [code_template] `group_zscore(group_zscore(ts_std_dev(winsorize(ts_backfill(rel_ret_part, 120), std=4), 66),densify(bucket(group_rank(cap, sector),range='0.1, 1, 0.1')))`
- [code_template] `bucket(rank(cap), range='0.1, 1, 0.1'))), -1), -1)`
- [code_template] `winsorize(ts_backfill(rel_ret_part, 120), std=3), 66)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
