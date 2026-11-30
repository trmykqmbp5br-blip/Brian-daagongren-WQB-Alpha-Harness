---
title: "【实战经验】ASI/ILLIQUID_MINVOL1M数据集的Alpha研究：低流动性池子的特殊性"
type: forum_insight
permalink: memory/forum_insights/forum_41373914686103_-asi-illiquid_minvol1m-a
item_id: 41373914686103
votes: 0
tags: [forum, high_turnover, concentrated_weight]
---

# 【实战经验】ASI/ILLIQUID_MINVOL1M数据集的Alpha研究：低流动性池子的特殊性

## Observations
- [summary] 最近我在研究ASI/ILLIQUID_MINVOL1M这个低流动性数据集，发现它和USA TOP3000这类大池子有一些显著不同的特征，值得分享出来供大家参考。

1. Turnover特征差异

在TOP3000中，一个正常Alpha的Turnover通常在0.2-0.4区间。但在ILLIQUID_MINVOL1M中，我的几个成功Alpha的Turnover都落在
0.08-0.12
，明显更低。这和低流动性股票的交易特性有关——它们本身就很难高频调仓，所以信号的设计必须适配这种约束。

实践建议
：在低流动性数据集做Alpha时，先考虑用`signed_power`把指数从1.0提高到1.5左右，这一步可以在不伤害信号逻辑的前提下有效压低Turnover。

2. 数据覆盖度问题

ILLIQUID_MINVOL1M的NaN占比明显高于TOP3000（约15-25%）。这意味着
`ts_backfill`几乎是必须的步骤
，否则覆盖率警告很难通过。

实践建议
：在核心信号之前先用`ts_backfill(field, 22)`做数据回填，注意回填后Turnover会小幅上升，需要在Decay计划里预留空间。

3. 中性化方式的选择

低流动性股票的行业集中度往往更高，用SUBINDUSTRY中性化可能会过于激进，导致信号被过度抹平。我尝试过MARKET中性化和INDUSTRY中性化，效果相对更好。

实践建议
：低流动性数据集可以优先尝试MARKET或INDUSTRY中性化，SUBINDUSTRY中性化谨慎使用。

4. 窗口参数的特殊性

低流动性股票的价格波动更受"流动性事件"驱动，而不是持续的市场信息流。这意味着
太短的窗口参数（比如5天）可能捕捉不到有效信号
，太长的窗口参数又可能错过流动性事件的机会窗口。

实践建议
：在ILLIQUID_MINVOL1M中，窗口参数66（约一个季度）往往比22更有意义，因为低流动性股票的信息更新周期本身就更长。

以上是我在ASI/ILLIQUID_MINVOL1M数据集的一些初步经验。不知道各位顾问是否有类似数据集的实战心得？欢迎补充讨论。
- [code_template] `ts_backfill(field, 22)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
