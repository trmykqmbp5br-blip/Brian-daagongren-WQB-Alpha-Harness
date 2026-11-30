---
title: "【Alpha灵感】GTS Factor"
type: forum_insight
permalink: memory/forum_insights/forum_25825455287703_-alpha-gts-factor
item_id: 25825455287703
votes: 0
tags: [forum, low_fitness, low_sharpe, concentrated_weight]
---

# 【Alpha灵感】GTS Factor

## Observations
- [summary] Alpha 核心思路：具有高商誉对销售额比率的股票表现不如该比率低的股票，特别是在那些进行更复杂并购的公司和拥有过度自信CEO的公司中更为明显。

Alpha setting：USA TOP3000 Fast Factors Delay1 Decay4 Truncation0.1

根据论文所述，提炼出的主信号是商誉对销售额比率（前加负号），按季度补缺后，用ts_regression与return进行回归，取predicted value, 具体式子为：

a = Ts_backfill(fnd6_acqgdwl, 63)/ts_backfill(sales,63);

aa = -ts_regression(a, ts_product(returns + 1, 63) - 1,512,lag = 1,rettype = 3)

虽然有一定信号但效果不理想，接下来进行增强。

论文中提到“进行更复杂并购的公司和拥有过度自信CEO的公司中更为明显”，其中关于“过度自信CEO”没找到很合适的字段去表示，找到了一些关于并购的数据字段后，选择用trade_when进行增强。同时论文里提到的作用范围关键词是industry，再加上group的operator，再进行异常值处理等操作，得到了一个可以提交的Alpha：

a = Ts_backfill(fnd6_acqgdwl, 63)/ts_backfill(sales,63);

aa = -ts_regression(a, ts_product(returns + 1, 63) - 1,512,lag = 1,rettype = 3);

trade_when(vec_range(mws46_mcv),group_zscore(winsorize(Ts_backfill(aa,63),std=4),industry),-1)

sharpe1.61, fitness1.04

Alpha的模板：

a = 基本面数据字段比值
aa = ts_regression(a, return相关, t, lag = , rettype = )

trade_when (事件相关数据, group_operator(winsorize(aa, std)), other_alpha)

探索该Alpha遇到的困难与踩过的坑：

遇到了weight test这一项pass不了的问题，检查coverage和truncation发现没有影响，后判断是trade_when的条件选择可以再进行调整，我用到的是个vector data field，更换了几个vector_operator之后问题解决了。

最后的时候也遇到了prod_corr高的问题，更换了一下return的表达方式后可以提交了，但还是略高。

这个Alpha还有很多需要改进的地方，我对于vector data等的运用也需要继续学习，希望大家多多指教，谢谢！
- [code_template] `ts_backfill(sales,63)`
- [code_template] `ts_regression(a, ts_product(returns + 1, 63) - 1,512,lag = 1,rettype = 3)`
- [code_template] `trade_when(vec_range(mws46_mcv),group_zscore(winsorize(Ts_backfill(aa,63),std=4),industry),-1)`
- [code_template] `ts_regression(a, return相关, t, lag = , rettype = )`
- [code_template] `trade_when (事件相关数据, group_operator(winsorize(aa, std)), other_alpha)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[LOW_FITNESS]]
