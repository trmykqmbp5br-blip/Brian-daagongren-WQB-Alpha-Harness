---
title: "【Data】怎么用 bucket 分桶？选字段比调档数更重要"
type: forum_insight
permalink: memory/forum_insights/forum_45206762830615_-data-bucket
item_id: 45206762830615
votes: 0
tags: [forum, low_sharpe]
---

# 【Data】怎么用 bucket 分桶？选字段比调档数更重要

## Observations
- [summary] 做分桶时，我会先问一句：如果还没看过回测，我能解释为什么这些股票应该放在一起比吗？拿机构买卖广度来说，买方比卖方多 5 家，放在只有十几家机构持股的股票上，和放在几百家机构持股的股票上，代表的参与强度可能不同。这就是按机构持有人数分桶的理由。
没有哪个字段能保证不过拟合。比较稳妥的做法是先用经济逻辑确定比较对象，把分组规则定下来，再看它在不同时间段还能不能改善结果。
什么样的数据适合拿来分桶
规模或流动性。
如果原始信号天然随公司规模变大，比如成交股数、机构买卖家数，可以按市值或一段时间的平均成交额分档。先说清楚要控制的是规模还是交易活跃度，挑一个能解释这个差异的字段。若信号本身就想捕捉小盘或流动性溢价，按同一个维度分桶也可能把有效差异一起抹掉。
已有行业或国家标签。
比盈利能力时，行业往往有直接的经济理由。做全球因子时，国家可以作为披露和市场制度的对照。它们已有组别，直接用作组键即可。小宇宙里尤其要检查交叉分组后还剩多少只票。
在打分时已经可见的状态。
如果要比较机构买卖的广度，已披露的持有人数可以刻画原有覆盖。要研究披露事件前的可比性，就用当时已经可见的前一期快照。报告期归属和数据可用日要分清，给字段加一天延迟也不能代替这个检查。
我会先排除两类做法。一类是拿未来收益、全样本 Sharpe 或其他事后结果定义组。另一类是把同一个信号先切成高低档，再拿它本身在档内排名。后一种会改
- [code_template] `rank(-ts_sum(returns, 5))`
- [code_template] `group_rank(-ts_sum(returns, 5), bucket(rank(cap), range='0, 1, 0.2'))`
- [code_template] `ts_mean(volume * vwap, 20)`
- [code_template] `group_rank(-ts_sum(returns, 5), bucket(rank(liquidity), range='0, 1, 0.2'))`
- [code_template] `ts_delay(ts_std_dev(returns, 63), 5)`
- [code_template] `group_rank(-ts_sum(returns, 5), bucket(rank(past_vol), range='0, 1, 0.2'))`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[LOW_SHARPE]]
