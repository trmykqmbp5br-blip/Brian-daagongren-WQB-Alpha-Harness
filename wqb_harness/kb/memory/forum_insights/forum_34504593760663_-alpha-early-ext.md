---
title: "【内容不符直通不通过】[alpha灵感] 基于Early-Extreme Ranking Framework（简称 EER）产生的交易信号"
type: forum_insight
permalink: memory/forum_insights/forum_34504593760663_-alpha-early-ext
item_id: 34504593760663
votes: 0
tags: [forum, high_turnover, low_fitness, low_sharpe, low_margin]
---

# 【内容不符直通不通过】[alpha灵感] 基于Early-Extreme Ranking Framework（简称 EER）产生的交易信号

## Observations
- [summary] 很高兴能加入到WorldQuant BRAIN，下面开始讲解我的灵感来源：

此框架基于我开发的客流数据分析大屏中动态图形底层处理数据的函数转化而来。

框架：

group_rank( ts_arg_{max|min}(量值, 回看长度), densify(排名维度) ).

解释：

为了方面理解，我用公交客流量来生成调度信号来讲解此框架的含义。

选值-（量值）。
把单条线路上的公交车上客流数据为基准，这里的客流数据是根据（支付方式来的，微信支付，支付宝，网银，公交一卡通，投币，等相加得到数据。

极值-（ts_arg_{max|min}）
在一个星期内，找出这条线路中客流最早冲到最高的那一天，把“这天”记下来——这就是极值时间点（当然在公交公司没有做空的概念所以不存在min，只有max冲高的那天（大多数情况下是周五下午，因为学生过周末）。

排序-（group_rank）
把各线路冲高的那天在全公司线路（densify(公交公司)）内做排名，名次越靠前说明客流量越大越需要调度很多的车辆。

交易-（在公交公司可以表达为调度）

这里举个小案例：我们公司的23路上下行分别在我是的第一个高级中学和第二高级中学，周五下午会有大量学生乘车，但是23路平时运行计划是上下行各6台，远远不能满足客流量，所以就会从客流量低的线路调用车辆来满足运营。同理这四步连起来，就能把任何财务或估值数据变成直观的交易信号，这里可以是做多或者是做空。

应用：代入平台数据

这里我们就用Analyst Estimate Data for Equity中的两个参数来做案例：

anl4_ebitda_value  ：息税折旧摊销前利润 - 公布的财务价值

anl4_medianepsbfam：息税折旧摊销前利润 - 估计值中位数

由于图片总是贴不上，只能贴入数值了。

组合式子1：

group_rank(ts_arg_min(anl4_ebitda_value / anl4_medianepsbfam, 22),densify(subindustry))

第一次回测结果：

Sharpe：1.62
Turnover：13.34%
Fitness：1.03
Returns：5.36%
Drawdown：2.47%
Margin：8.04‱

组合式子2：

group_rank(ts_arg_min(anl4_ebitda_value / anl4_medianepsbfam, 120),densify(subindustry))

第二次回测结果：

Sharpe：1.67

Turnover：5.00%

Fitness：1.00

Returns：4.50%

Drawdown：3.81%

Margin：18.03‱

Year

Sharpe

Turnover

Fitness

Returns

Drawdown

Margin

Long Count

Short Count

2018

2.49

5.22%

1.53

4.69%

1.08%

17.99‱

1129

1104

2019

1.72

4.79%

0.94

3.71%

1.22%

15.49‱

1142

1114
- [code_template] `group_rank( ts_arg_{max|min}(量值, 回看长度), densify(排名维度) )`
- [code_template] `group_rank(ts_arg_min(anl4_ebitda_value / anl4_medianepsbfam, 22),densify(subindustry))`
- [code_template] `group_rank(ts_arg_min(anl4_ebitda_value / anl4_medianepsbfam, 120),densify(subindustry))`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
