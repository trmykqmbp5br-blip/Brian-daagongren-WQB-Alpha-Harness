---
title: "【Alpha 模板】Earnings模板分享，低相关性，助你横向点塔（干货满满，不来将会错失一个亿）"
type: forum_insight
permalink: memory/forum_insights/forum_40790666727575_-alpha-earnings
item_id: 40790666727575
votes: 0
tags: [forum, concentrated_weight, self_correlation]
---

# 【Alpha 模板】Earnings模板分享，低相关性，助你横向点塔（干货满满，不来将会错失一个亿）

## Observations
- [summary] 继上次分享Risk模板后，又来分享模板啦，针对Earnings类型的数据，模板使用了ts_backfill（）回填，模板如下：

`<time_series_operator/>(ts_backfill(<data_field/>,<days_1/>), <days_2/>)`

其中：

1.data_field使用的是USA/D1/ILLIQUID_MINVOL1M/earnings_sent_matrix（仅有7个数据,但USA,GLB,EUR三个区域都有）;

2.time_series_operator并没有太多限制，我使用的是ts_arg_max，ts_av_diff，ts_quantile，ts_scale，ts_zscore等；

3.days_1使用的是10和252，days_2则是252。

至于Neutralization和Universe大家可以自行选择（温馨提示：USA的Universe使用ILLIQUID_MINVOL1M更易出货，且相关性更低）

在回测过程中发现ts_mean可以替换ts_backfill（猜想ts_sum亦可替换），即

`<time_series_operator/>(ts_mean(<data_field/>,<days_1/>), <days_2/>)`

由于这只是低阶模板，可能在回测后存在相关性过高的情况（但目前相关性并不高，原因我在后面说明），所以可以在外面再嵌套一个时间序列操作符,这样可以降低相关性，即

`<time_series_operator/>(<time_series_operator/>(ts_backfill(<data_field/>,<days_1/>), <days_2/>),<days_2/>)`

Alphas表现展示：

1、USA / positive_sentiment_probability_3;

2、EUR / sentiment_weighting_method1;

USA和EUR区域各列举了一个，仅通过这个低阶模板我便点亮了这两个区域的Earnings；

当然这个模板对GLB区域也是通用的，由于GLB区域回测较慢，我还没有开始回测，所以仅通过这一个模板就可以帮助你横向点塔。

然后回到相关性的问题，有的人会说这个模板光回测出Alphas有什么用，相关性过不了也没用呀，如图，昨天我仅回测了2000多次，便轻松提交了6个rea，而且还剩下很多可以提交的。

众所周知，所有顾问的入门数据都是USA区域的，所以USA区域是最多人在做的，也就是说它的相关性是最难达标，很多时候即使你回测出表现不错的Alpha，可能也会因为相关性太高而提交不了，那这个一阶模板（因为现在ts_backfill不计入操作符使用数量当中，所以可以算作一阶
- [code_template] `ts_backfill(<data_field/>,<days_1/>), <days_2/>)`
- [code_template] `ts_mean(<data_field/>,<days_1/>), <days_2/>)`
- [code_template] `ts_backfill(<data_field/>,<days_1/>), <days_2/>),<days_2/>)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[CONCENTRATED_WEIGHT]]
