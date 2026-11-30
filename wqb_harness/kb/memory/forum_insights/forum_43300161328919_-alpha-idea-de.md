---
title: "【Alpha Idea】从'分析师上调'到'组内归一'一个 DEU 盈利预测修正因子的完整挖掘记录"
type: forum_insight
permalink: memory/forum_insights/forum_43300161328919_-alpha-idea-de
item_id: 43300161328919
votes: 0
tags: [forum, high_turnover, low_fitness, low_sharpe, low_margin]
---

# 【Alpha Idea】从"分析师上调"到"组内归一"一个 DEU 盈利预测修正因子的完整挖掘记录

## Observations
- [summary] 参加征文，不想写虚的。下面按要求的五块来，数字都是平台真实回测，不是脑补。

一、核心 Idea

"分析师上调盈利预测能赚钱吗？"这问题老掉牙了，但我把它换了个问法：
别问"谁被上调最多"，要问"同一行业里，谁比同行被上调得狠"

逻辑很简单：整个汽车板块一起被上调时，你做多"上调最多"那只，其实是在做多汽车，不是真信号。我要的是行业内部的相对差。BRAIN 有
`group_scale`
这种"组内归一"算子，正好能干这事。一句话的 idea，后面全是围着它打磨。

二、数据处理

用的是 analyst7 域两个字段：

`est_12m_gps_raised_1wk`
：近 1 周 EPS 上调（短期、快）

`est_12m_gps_raisednum_4wks`
：近 4 周上调家数（中期、稳）

两个窗口一起用，短期惊喜 + 中期确认，比赌一个窗口稳。处理就两步：各自 rank（拉到同量纲），然后等权相加。我没加权——试过，权重在 1.0~1.3 之间是平的，没差别，等权最干净。

（实话：这步我花时间最少，BRAIN 字段质量够高，功夫在后面。）

三、实现方式

初版很朴素，sector 内 z-score：

`group_zscore(rank(est_12m_gps_raised_1wk) + rank(est_12m_gps_raisednum_4wks)
- [code_template] `group_zscore(rank(est_12m_gps_raised_1wk) + rank(est_12m_gps_raisednum_4wks), sector)`
- [code_template] `group_scale(rank(est_12m_gps_raised_1wk) + rank(est_12m_gps_raisednum_4wks), sector)`
- [code_template] `rank(A) + rank(B), 分组维度 )`
- [code_template] `ts_mean( rank(operating_efficiency_component_raw_score) + rank(ts_delta(operating_efficiency_component_raw_score, 36)), 2 )`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
