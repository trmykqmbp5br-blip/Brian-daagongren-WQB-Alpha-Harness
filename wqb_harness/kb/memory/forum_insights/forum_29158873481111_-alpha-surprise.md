---
title: "【Alpha灵感】通过surprise预测收益"
type: forum_insight
permalink: memory/forum_insights/forum_29158873481111_-alpha-surprise
item_id: 29158873481111
votes: 0
tags: [forum, general]
---

# 【Alpha灵感】通过surprise预测收益

## Observations
- [summary] 灵感来源

Valuation ratios, surprises, uncertainty or sentiment: How does financial machine learning predict returns from earnings announcements

https://papers.ssrn.com/sol3/papers.cfm?abstract_id=3577132

Alpha 核心思路

- 盈利与营收超预期的小盘成长股往往表现优于大盘。

- 盈利与营收不及预期的大盘价值股往往表现不佳。

实现思路: 市值小、超预期, 做多, 市值大,预期差, 做空;

字段:

cap 市值

star_eps_surprise_prediction_fq1 盈利惊喜

star_rev_surprise_prediction_fq1 收入惊喜，字段没权限，先不考虑

核心表达式：

group_neutralize(star_eps_surprise_prediction_fq1, bucket(rank(cap),range="0,1,0.5"));

cap以0.5为步长，分为两组，区分大小市值。

增强Alpha的信号

进一步优化：

1.论文提到成长股的表现更突出；

2.存在延迟漂移效应，影响时间达到60天。

优化后的表达式：

growth_factor = group_rank(

fnd17_price2bk * sales_growth,  # 高PB且高增长的成长股

subindustry

);

# 3. 市值分组内的信号计算

main_signal = group_rank(

star_eps_surprise_prediction_fq1 * (1 + growth_factor),  # 成长股的惊喜信号权重更大

bucket(rank(cap), range="0,1,0.1")

);

# 4. 延迟漂移效应

drift_signal = ts_mean(

main_signal,

60  # 使用更长的时间窗口捕捉完整的漂移效应

);

# 5. 最终信号

result = group_neutralize(

drift_signal,

bucket(rank(cap), range='0.1, 1, 0.1')

);

Alpha setting、performance

达到了可提交的程度：
- [code_template] `group_neutralize(star_eps_surprise_prediction_fq1, bucket(rank(cap),range="0,1,0.5"))`
- [code_template] `bucket(rank(cap), range="0,1,0.1")`
- [code_template] `bucket(rank(cap), range='0.1, 1, 0.1')`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
