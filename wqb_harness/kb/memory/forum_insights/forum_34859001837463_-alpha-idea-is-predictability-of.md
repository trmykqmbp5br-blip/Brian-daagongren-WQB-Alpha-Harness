---
title: "[Alpha Idea]Is predictability of industry returns after M&A announcement effictive ?"
type: forum_insight
permalink: memory/forum_insights/forum_34859001837463_-alpha-idea-is-predictability-of
item_id: 34859001837463
votes: 0
tags: [forum, self_correlation]
---

# [Alpha Idea]Is predictability of industry returns after M&A announcement effictive ?

## Observations
- [summary] 最近在根据论文构建alpha的 idea，其中这篇论文论述的核心观点及内容非常典型来用于构建alpha ida。

这篇论文基本信息如下：

题目：
Predictability of Industry Returns After M&A Announcement

作者：
Christian Funke, Timo Gebken, Lutz Johanning, Gaston Michel

论文核心内容概述

这篇论文研究了
并购（M&A）公告后，目标公司所在行业的股票回报是否具有可预测性。

核心方法：事件研究法 + 投资组合分析

事件研究：
计算并购公告窗口期（如公告日前后几天）内目标公司所在行业的
异常回报
（Abnormal Returns, ARs）和
累计异常回报
（Cumulative Abnormal Returns, CARs）。这用于衡量公告对行业的
即时冲击

投资组合分析：
这是检验
可预测性
的关键。

构建行业组合：
在每个并购公告事件后，根据特定标准（如公告后短期表现、公告本身特征）将目标公司所在行业进行分组（例如，表现最好的行业组合 vs 表现最差的行业组合）。

持有期检验：
在公告后的不同持有期（如1个月、3个月、6个月、1年、2年、3年）内，跟踪这些行业组合的
买入并持有超额回报
（Buy-and-Hold Abnormal Returns, BHARs）或
累计超额回报
（Cumulative Abnormal Returns, CARs）。

我根据论文提到的核心方法首先构建了alpha的雏形，数据字段取mws85_sentiment

anl8_bessplitptg_d1_value，snt1_d1_earningssurprise，

其中mws85_sentiment 代表公告发布后的事件反映,anl8_bessplitptg_d1_value 为并购事件中目标公司的价格。异常回报用公式(snt1_d1_earningssurprise*close);

Alpha表达式如下：

a=-ts_regression(vec_avg(mws85_sentiment),vec_avg(anl8_bessplitptg_d1_value),22);#a的值越高，并购公告产生的反应越大，这用于衡量公告对行业的
即时冲击

abnomal_return=(snt1_d1_earningssurprise*close);#异常收入，由于公告事件产生的超过平时的收入

b=rank(a)>0.7?ts_mean(abnomal_return,22):nan;# 用rank(a)进行打分，分数大于0.7时，捕捉产生异常收入的股票。

c=group_rank(b,densify(bucket(group_rank(cap, sector),range='0.1, 1, 0.1')));#在行业内进行Cap 分组，并捕捉行业中产生异常收入的股票，对行业中排名高的股票做多。

Alpha 雏形构建完成后进行回测。回测信号处于斜率稍低但稳定上升的曲线状态，曲线表现平稳，并且有信号出现。

再研读论文，论文中提到
横截面回归分析：
进一步控制其他可能影响行业回报的因素（如行业规模、估值、动量、波动性等），检验并购公告事件本身及其特征（如交易规模、支付方式、行业相关性）对行业未来超额回报的
预测能力

我将动量和估值这2个影响行业回报的因素引入al
- [code_template] `ts_regression(vec_avg(mws85_sentiment),vec_avg(anl8_bessplitptg_d1_value),22)`
- [code_template] `rank(a)>0.7?ts_mean(abnomal_return,22)`
- [code_template] `group_rank(b,densify(bucket(group_rank(cap, sector),range='0.1, 1, 0.1')))`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[SELF_CORRELATION]]
