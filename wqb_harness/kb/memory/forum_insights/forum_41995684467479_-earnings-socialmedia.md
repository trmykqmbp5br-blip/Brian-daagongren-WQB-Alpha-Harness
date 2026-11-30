---
title: "事件驱动字段（Earnings/SocialMedia）别盲用 ts_rank(252)：半衰期决定窗口，否则在拟合噪声"
type: forum_insight
permalink: memory/forum_insights/forum_41995684467479_-earnings-socialmedia
item_id: 41995684467479
votes: 0
tags: [forum, low_sharpe]
---

# 事件驱动字段（Earnings/SocialMedia）别盲用 ts_rank(252)：半衰期决定窗口，否则在拟合噪声

## Observations
- [summary] 论坛里写 earnings1
`ts_rank(call_sentiment, 252)`
、social1
`ts_rank(ts_mean(sentiment,5),252)`
——252 对日频动量合理，但对
事件驱动字段是错的
：半衰期决定窗口，用错等于拟合噪声。

1. earnings 季度更新，252 跨季跳变。
USA/TOP3000/D1 下
`call_sentiment`
只在财报日跳变、其余重复值。
`ts_rank(...,252)`
把一整年拉成单调秩，跨财报季边界剧烈跳变，Sharpe 虚高到 1.3、实际才 0.7。改用
`ts_decay_linear(..., d=20)`
短窗，或先
`ts_backfill`
对齐事件日。

2. social 衰减快，252 平滑掉信号。
D0 信号半衰期几天，
`ts_rank(252)`
等价于慢趋势，丢掉 social 最核心的实时情绪。该用
`ts_mean(5)`
+
`ts_decay_linear(10)`
，IC 比 252 高约 2 倍。

3. 跨 region 覆盖差异。
social 在非热门票/CHN 覆盖低，裸用退化成只在热门票灵。先
`get_datafields`
查 social1 在你 region 的 coverage 再定 universe；earnings 还有 D0/D1，D0 事件当日进易过拟合，D1 更稳。

事件字段的窗口，跟着数据更新频率走，别跟着模板走。
- [code_template] `ts_rank(252)`
- [code_template] `ts_rank(call_sentiment, 252)`
- [code_template] `ts_rank(ts_mean(sentiment,5),252)`
- [code_template] `ts_rank(...,252)`
- [code_template] `ts_decay_linear(..., d=20)`
- [code_template] `ts_decay_linear(10)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[LOW_SHARPE]]
