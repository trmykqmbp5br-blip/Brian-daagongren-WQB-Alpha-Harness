---
title: "【Alpha 灵感】Are Cash Flows Better Stock Return Predictors than Profits?"
type: forum_insight
permalink: memory/forum_insights/forum_33316272949527_-alpha-are-cash-flows-better
item_id: 33316272949527
votes: 0
tags: [forum, high_turnover, low_fitness, low_sharpe, low_margin]
---

# 【Alpha 灵感】Are Cash Flows Better Stock Return Predictors than Profits?

## Observations
- [summary] 我根据论坛里的一个文章，把对应的研报

Research Paper 04: Are Cash Flows Better Stock Return Predictors than Profits? – WorldQuant BRAIN
看了下，发现了其核心的观点是“发现最高现金流组的股票在风险调整后每年的回报比最低现金流组高出超过10%”。

我根据这个观点构建了alpha表达式：

#论文将样本股票按照直接法现金流指标分为十组（十等分），

#发现最高现金流组的股票在风险调整后每年的回报比最低现金流组高出超过10%

ch=fnd7_ointfund_qfcnao;#Net Cash Flow from Operating Activities

grp=bucket(rank(cap),range="0,1,0.1");

ch_adj=winsorize(ts_backfill(ch,252),std=4);

a1=group_rank(ch_adj,grp);

#a1>=0.9;

b=ts_sum(eps,252);

ts_regression(a1,b,252);

其中data的选择，我用了"fnd7_ointfund_qfcnao"这个字段是最能体现直接法现金流的净额计算的。直接法的现金流= 经营活动现金流入-经营活动现金流出; 也就是经营活动现金流净额。

因为是财务数据，我把该字段进行了回填，研报提出“每年的回报”来着重突出其股票收益的程度。因此我用了ts_sum ,窗口期为1年；然后，我把 1年的股票收益和“经营活动现金流净额” 进行了regression，窗口期用1年，因为是财务数据regression， 窗口期不合适过短。

最后，中性化 选择industry。成功提交.

Sharpe

Turnover

Fitness

Returns

Drawdown

Margin

2.01

10.70%

1.4<
- [code_template] `bucket(rank(cap),range="0,1,0.1")`
- [code_template] `winsorize(ts_backfill(ch,252),std=4)`
- [code_template] `group_rank(ch_adj,grp)`
- [code_template] `ts_sum(eps,252)`
- [code_template] `ts_regression(a1,b,252)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
