---
title: "【Super Alpha Combo 灵感】分享几个有意思的 Combo 表达式：获得更多三五！"
type: forum_insight
permalink: memory/forum_insights/forum_41771840601495_-super-alpha-combo-c
item_id: 41771840601495
votes: 0
tags: [forum, high_turnover, self_correlation]
---

# 【Super Alpha Combo 灵感】分享几个有意思的 Combo 表达式：获得更多三五！

## Observations
- [summary] 分享几个 Super Alpha 的 Combo 表达式：给“三五”低相关 SA 多一点可能

最近看不少人在做低相关性的 Super Alpha，尤其是常说的
“三五”
这一类， 卡在相关性上。我把自己平时会试的几个 Combo 表达式整理一下，大家可以加入到Super Alpha的自动化代码里。

先说在前面：这些表达式不是万能的，也不是每个 Selection 都会变好。 有些 Selection 上会明显降相关，甚至 Combo PnL 也会超越等权表现；但换一组 Selection 或换一个池子， 也可能没提升，甚至变差。所以更适合当作批量尝试的候选，而不是直接照搬。

核心思路：
从费后 PnL、稳定性、胜率、回撤、下行风险这些角度给 Alpha 重新打分。 有时候权重变一下，组合内部的相关性结构也会跟着变。

一、基础假设

下面这些表达式都基于
generate_stats(alpha)
。我一般会先把交易成本扣掉，再用费后 PnL 做权重。

stats.pnl
：当日 PnL，不是累计值
stats.trade_shares
：当日交易股数
stats.turnover
：当日换手率，不过在 Combo 里有些ts_op要小心
stats.returns
：当日收益率，约等于 PnL / Book Size

BRAIN 里 Book Size 可以按
20,000,000
处理，美股交易成本我这里粗略按
每股 0.01
估算：

stats = generate_stats(alpha);
net_daily_pnl = stats.pnl - stats.trade_shares * 0.01;

二、几个可以试的 Combo 表达式

1. 按过去一年累计费后收益赋权

这是最直观的一种。谁过去一年费后赚得多，谁权重高。它不太管波动，所以适合先做一个收益导向的 baseline。

stats = generate_stats(alpha);
net_daily_pnl = stats.pnl - stats.trade_shares * 0.01;
ts_sum(net_daily_pnl, 252)

2. 按费后收益稳定性赋权

这个偏保守。波动越小，权重越高。有些 Alpha 单看收益还可以，但日 PnL 抖得很厉害，用这个会被压下来。

stats = generate_stats(alpha);
net_daily_pnl = stats.pnl - stats.trade_shares * 0.01;
1 / (ts_std_dev(net_daily_pnl, 252) + 0.001)

3. 按胜率赋权

这个只看“赚钱天数比例”，不太在意一天赚多少，按照统计学概率来进行加权。对于一些 PnL 不爆炸、但比较稳的 Selection，偶尔会有不错效果。

stats = generate_stats(alpha);
net_daily_pnl = stats.pnl - stats.trade_shares * 0.01;
win_days = if_else(net_daily_pnl > 0, 1, 0);
win_rate = ts_sum(win_days, 2
- [code_template] `ts_sum(net_daily_pnl, 252)`
- [code_template] `ts_std_dev(net_daily_pnl, 252) + 0.001)`
- [code_template] `if_else(net_daily_pnl > 0, 1, 0)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
