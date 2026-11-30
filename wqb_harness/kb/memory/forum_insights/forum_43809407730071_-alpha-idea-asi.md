---
title: "【Alpha Idea】ASI 双字段组合：模型预测看同行，置信度看国家"
type: forum_insight
permalink: memory/forum_insights/forum_43809407730071_-alpha-idea-asi
item_id: 43809407730071
votes: 0
tags: [forum, high_turnover, self_correlation]
---

# 【Alpha Idea】ASI 双字段组合：模型预测看同行，置信度看国家

## Observations
- [summary] 这次分享一条 ASI 的双字段 Alpha，表达式是：

`ts_target_tvr_decay(multiply(group_rank(ts_mean(quantile_label_1bucket_20day_ohlcv,5),subindustry),group_rank(ts_mean(ts_backfill(vec_sum(exposure_estimation_confidence_score),252),60),country)),lambda_min=0,lambda_max=1,target_tvr=0.028)`

思路不复杂。
一边用模型给出的20日收益预测，在细分行业里做排名；另一边用暴露估计置信度，在国家内做排名。两个排名相乘以后，再用目标换手算子处理。
我一开始的想法是让模型预测负责选股方向，置信度这一边负责调整分数。不过这里要先说清楚：第二个字段并不是收益预测模型自己的置信度，不能把它直接理解成“模型越有把握，仓位就越大”。

目前只讨论这一版的结果。相关性、样本外和后面提到的对照，我都还没有放出来，所以这里不提前下结论。

模型预测这一边

第一个字段是：

`quantile_label_1bucket_20day_ohlcv`

虽然名字里有
`quantile`
和
`bucket`
，但字段页写的是：未来20日市场中性收益的连续回归预测，类型是浮点数，而且提示使用前需要做缩尾。

所以它不是分位桶编号，也不是概率。

数据集介绍里提到，这类字段是把价量时间序列转换成图像，再交给预训练卷积神经网络分析。这里使用的是平台已经生成好的预测结果，不是在表达式里重新训练模型。

当前先取5日均值：

`ts_mean(quantile_label_1bucket_20day_ohlcv, 5)`

主要是不想让单日预测直接决定全部分数。

不过，5日均值不代表拿到了五份完全独立的信息。字段预测的是未来20日收益，相邻几天的预测区间本身就有大量重叠。这里更多是在平滑预测状态，而不是增加五次独立判断。

平滑后，再放到细分行业里排名：

`group_rank(forecast_state, subindustry)`

也就是比较同一细分行业内，哪些公司的平均预测更靠前。

这样做以后，模型预测的绝对幅度会被弱化。预测0.5%和1%的差距，不会原样进入最终分数，主要保留的是同行之间的顺序。

这有好处，也有代价。

好处是不会过度依赖模型输出的绝对刻度；代价是同行预测全部为负时，仍然会有股票排在前面。高排名只能说明“比同行高”，不能自动理解成预测收益为正。

这条分支现在还有一个比较明确的问题：字段页要求先缩尾，但当前表达式没有显式处理。

后面虽然做了排名，但排名只能限制最终输出范围，不能消除极端值对前面5日均值的影响。某一天的异常预测，仍然可能改变均值和最终排序。

所以后面要改的话，我会先补缩尾，不会先急着调5日窗口。

置信度这一边，不是模型预测置信度

第二个字段是：

`exposure_estimation_confidence_score`

字段页把它定义为 Vector，表示暴露估计值的可靠程度。

这里的关键词是“暴露估计”。

它不是前面那个收益预测模型配套输出的置信度，也不能直接解释成预测胜率。两个字段名字放在一起很容易让人误以为它们是一套模型里的“预测值＋置信度”，但目前的字段说明并不支持这种说法。

我现在能提出的假设只是：
- [code_template] `ts_target_tvr_decay(multiply(group_rank(ts_mean(quantile_label_1bucket_20day_ohlcv,5),subindustry)`
- [code_template] `group_rank(ts_mean(ts_backfill(vec_sum(exposure_estimation_confidence_score),252),60),country)),lambda_min=0,lambda_max=1,target_tvr=0.028)`
- [code_template] `ts_mean(quantile_label_1bucket_20day_ohlcv, 5)`
- [code_template] `group_rank(forecast_state, subindustry)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
