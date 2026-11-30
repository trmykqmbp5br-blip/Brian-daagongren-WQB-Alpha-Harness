---
title: "【Alpha灵感】通过Surprise预测收益及成长型股票收益漂移"
type: forum_insight
permalink: memory/forum_insights/forum_29204750910231_-alpha-surprise
item_id: 29204750910231
votes: 0
tags: [forum, low_sharpe]
---

# 【Alpha灵感】通过Surprise预测收益及成长型股票收益漂移

## Observations
- [summary] 读论文
Valuation ratios, surprises, uncertainty or sentiment: How does financial machine learning predict returns from earnings announcements?

1. 基本表达式

`group_neutralize(star_eps_surprise_prediction_fq1 + star_rev_surprise_prediction_fq1, bucket(rank(cap), range = "0, 1, 0.1"))`

在USA，TOP3000，Delay 1条件下的回测结果如下（样本内Sharpe=0.62，return=3.77%）：

2. 表现提升

`a. revenue and earnings surprises are the main predictors for the contemporary reaction 收益和盈利的意外是当前反应的主要预测因素。 b. mostly fundamental ratios and forecast errors, is used to predict post-announcement returns 大部分基本面比率和预报误差被用以预测公告后的回报。 c. a delayed return drift for growth stocks 对于成长型股票，收益漂移较晚。`

提升想法：结合b和c，给出alpha的表现提升。成长型股票，通常拥有账面市值比（book-to-market ratio）较低、市盈率（price-to-earnings ratio）较高和市销率（price-to-sales ratio）较高的特点。筛选拥有上述特点的成长型股票，对其在盈利公告后的特定窗口（如5至60天）内持有然后抛售，实现信号。

数据字段：

账面市值比（book-to-market ratio）：mdl109_matrix_bookp

市盈率（price-to-earnings ratio）：fnd28_value_09102

市销率（price-to-sales ratio）：mdl31_ab1_pricesales_current

操作符：rank、条件判断操作符、ts_delay

alpha实现：

使用rank作用于nws12_mainz_peratio、mdl31_ab1_pricesales_current和-mdl109_matrix_bookp，三者相加。该值如果较大，意味着该股票是成长型股票的可能性较大。因此判断三者之和，如果和大于1.0，则使用ts_delay操作符获得30天之前的原始信号值，相当于延迟30个交易日交易该成长型股票；如果不大于1.0，则直接交易。

代码如下：

`raw_signal = group_neutralize(star_eps_surprise_prediction_fq1 + star_rev_surprise_prediction_fq1, bucket(rank(cap), range = "0, 1, 0.1")); rank(mdl31_ab1_pricesales_current) + rank(fnd28_value_09102) + rank(-mdl109_matrix_bookp) > 1.0 ? ts_delay(raw_signal, 30) : raw_signal`
- [code_template] `group_neutralize(star_eps_surprise_prediction_fq1 + star_rev_surprise_prediction_fq1, bucket(rank(cap), range = "0, 1, 0.1"))`
- [code_template] `rank(mdl31_ab1_pricesales_current) + rank(fnd28_value_09102) + rank(-mdl109_matrix_bookp) > 1.0 ? ts_delay(raw_signal, 30)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[LOW_SHARPE]]
