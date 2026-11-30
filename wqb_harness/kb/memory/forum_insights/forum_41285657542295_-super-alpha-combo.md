---
title: "分享几个 Super Alpha 的 Combo 表达式：给“三五”低相关 SA 多一点试法"
type: forum_insight
permalink: memory/forum_insights/forum_41285657542295_-super-alpha-combo
item_id: 41285657542295
votes: 0
tags: [forum, high_turnover, self_correlation]
---

# 分享几个 Super Alpha 的 Combo 表达式：给“三五”低相关 SA 多一点试法

## Observations
- [summary] 分享几个 Super Alpha 的 Combo 表达式：给“三五”低相关 SA 多一点试法

最近看不少人在做低相关性的 Super Alpha，尤其是常说的
“三五”
这一类， 卡在相关性或者 Combo PnL 上。我把自己平时会试的几个 Combo 表达式整理一下，算是一个小工具箱。

先说在前面：这些表达式不是万能模板，也不是每个 Selection 都会变好。我自己的体感是， 有些 Selection 上会明显降相关，甚至 Combo PnL 也会顺手变好；但换一组 Alpha 或换一个池子， 也可能完全没提升，甚至变差。所以更适合当作批量尝试的候选，而不是直接照搬定稿。

核心思路：
不要只用默认权重或者单一 ts_ir。可以从费后 PnL、稳定性、胜率、回撤、下行风险这些角度给 Alpha 重新打分。 有时候权重变一下，组合内部的相关性结构也会跟着变。

一、基础假设

下面这些表达式都基于
generate_stats(alpha)
。我一般会先把交易成本扣掉，再用费后 PnL 做权重。

stats.pnl
：当日 PnL，不是累计值
stats.trade_shares
：当日交易股数
stats.turnover
：当日换手率，不过在 Combo 里有些时间序列函数要小心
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
net_daily_pnl = stats.pnl - sta
- [code_template] `ts_sum(net_daily_pnl, 252)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
