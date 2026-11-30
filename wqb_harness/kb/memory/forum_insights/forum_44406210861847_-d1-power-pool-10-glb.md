---
title: "【经验分享】D1 Power Pool第10名——聊聊我在GLB地区交PPA的一些心得"
type: forum_insight
permalink: memory/forum_insights/forum_44406210861847_-d1-power-pool-10-glb
item_id: 44406210861847
votes: 0
tags: [forum, high_turnover, low_fitness, low_sharpe, self_correlation, low_margin]
---

# 【经验分享】D1 Power Pool第10名——聊聊我在GLB地区交PPA的一些心得

## Observations
- [summary] 一、先报利好

10月20号收到qq邮件，D1 Power Pool Oct'26 leaderboard出炉，第10名，奖金250刀。看到自己ID挂在第10行的时候反复确认了三遍。

先交代背景：我这次进榜靠的是GLB（Global）地区的PPA。GLB平时是出了名的难搞——回测慢、数据杂、信号容易水土不服，很多人不愿意碰，但我的体验是：越没人愿意碰的地方，竞争越小，PC越友好，反而适合冲PPA榜。

先放这批GLB PPA的体检数据，都是自己历史提交的真实统计：

- 主力PPA集中在8月中下旬到9月提交，一共5个进了PPA池
- Sharpe区间1.62-2.65，最高的O07P5Lev是2.65
- Turnover大部分在13%-21%，有一个极端低的1%（margin 126bp）
- 操作符平均5个，结构都不复杂

第10名不算什么大佬成绩，分享的主要是思路。特别是想写给那些觉得"PPA榜离自己很远"的朋友——我这批alpha没有一个Sharpe过3的，照样能上榜。

二、为什么选GLB：卷不过就换地方

先说最重要的一个认知：PPA是全球榜，分数看的是PPA池的综合质量，不是比谁单alpha Sharpe高。

USA的model和PV数据大家都在卷，PC动不动0.8起步，好不容易跑出个Sharpe 2.5，一查prod corr直接打回。GLB完全是另一番景象：用的人少，冷门数据集多，信号之间相关性天然低。低相关的稳健alpha在PPA池里是有价值的，不是只有高分才能上桌。

GLB实操上有两个坑提醒下：

1. 回测慢是真的慢，limit不要开太大，300个alpha以内比较稳，别一口气塞几千个，大概率超时。
2. GLB的数据覆盖和单区域不一样，ts_backfill和group_backfill基本是标配，不做缺失值处理信号会断。

三、我的PPA长什么样：三类结构

翻一遍这批进榜的PPA，主要是三类结构：

1. techindi预测分位数直接做截面标准化

代表是O07P5Lev（Sharpe 2.65，Fitness 2.39）：

zscore(group_backfill(predicted_first_quantile_ten_day_return_techindi19_1, subindustry, 250))

就一个操作：平台预计算的十分位收益预测字段，group_backfill补缺失后zscore标准化。4个操作符，经济逻辑直白——模型预测的高分位股票跑赢。这类字段的好处是平台已经把脏活累活干完了，你只需要把预测信号标准化干净，别画蛇添足。

另一个78jVJ2Y1是两个预测分位数字段相乘，再用signed_power放大+ts_target_tvr_decay把换手压到目标值：

ts_target_tvr_decay(signed_power(predicted_first_quantile_..._techindi6_2 * predicted_second_quantile_..._techindi19_1, 2), lambda_min=0, lambda_max=1, target_tvr=0.12)

这里学到一个重要技巧：target_tvr=0.12直接把turnover锁死在12%附近，比盲目调decay精准得多。GLB的aftercost评分对turnover很敏感，控不住换手一切白搭。

2. confidence_bucket类信号做拥挤/预期差

代表是Xg781jma（Sharpe 2.52，MINVOL1M）：

subtract(signed_power(group_zscore(confidence_bucket4_pricevol_calend
- [code_template] `zscore(group_backfill(predicted_first_quantile_ten_day_return_techindi19_1, subindustry, 250))`
- [code_template] `ts_target_tvr_decay(signed_power(predicted_first_quantile_..._techindi6_2 * predicted_second_quantile_..._techindi19_1, 2)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
