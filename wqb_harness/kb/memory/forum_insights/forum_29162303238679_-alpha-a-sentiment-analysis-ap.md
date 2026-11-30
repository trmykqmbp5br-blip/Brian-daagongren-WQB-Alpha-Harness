---
title: "【Alpha灵感】A Sentiment Analysis Approach to the Prediction of Market Volatility"
type: forum_insight
permalink: memory/forum_insights/forum_29162303238679_-alpha-a-sentiment-analysis-ap
item_id: 29162303238679
votes: 0
tags: [forum, high_turnover, low_fitness, low_sharpe, self_correlation]
---

# 【Alpha灵感】A Sentiment Analysis Approach to the Prediction of Market Volatility

## Observations
- [summary] 本帖是参加《带你读论文》系列活动课后征文竞赛帖。

文章标题和作者
A Sentiment Analysis Approach to the Prediction of Market Volatility
JUSTINA DEVEIKYTE,HELYETTE GEMAN, CARLO PICCARI, ALESSANDRO PROVETTI

论文链接：
https://arxiv.org/abs/2012.05906

文章idea：
这篇论文探讨了如何利用金融新闻和推特等社交网络中的情绪得分来预测股票的收益和波动。研究发现，情绪分析在金融建模中具有重要价值，特别是在 portfolio 优化和风险管理方面。文中定义了一种情绪得分的计算方法。

情绪得分计算公式如下：
Alpha实现思路
初步的表达式：
sent_socre = (vec_sum(nws31_d1_sentimentpositive) - vec_sum(nws31_d1_sentimentnegative))/(vec_sum(nws31_d1_sentimentpositive) + vec_sum(nws31_d1_sentimentneutral) + vec_sum(nws31_d1_sentimentnegative));
group_rank(sent_socre, market)

settings

可提交版本

相关性

Alpha performance均达到要求的阈值，且可提交成功：

Sharpe>1.3, turnover<50%, return>8%, fitness>0.7, pro-corr<0.65

Alpha的模板
{rank_op}({group_op}(volume/ts_sum(volume,252),market)*{group_op}({ts_op1}({ts_op2}(winsorize(ts_backfill({sent_score}, 120), std=4), 240),{days1}),market)*{group_op}(-ts_delta(close,{days2}),market))
for sent_score in score_list:
for ts_op1 in one_param_ts_ops:
for t
- [code_template] `vec_sum(nws31_d1_sentimentpositive) - vec_sum(nws31_d1_sentimentnegative))/(vec_sum(nws31_d1_sentimentpositive) + vec_sum(nws31_d1_sentimentneutral)`
- [code_template] `vec_sum(nws31_d1_sentimentnegative))`
- [code_template] `group_rank(sent_socre, market)`
- [code_template] `ts_sum(volume,252),market)*{group_op}({ts_op1}({ts_op2}(winsorize(ts_backfill({sent_score}, 120), std=4), 240),{days1}),market)`
- [code_template] `ts_delta(close,{days2}),market))`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
