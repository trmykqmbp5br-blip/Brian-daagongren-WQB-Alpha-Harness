---
title: "无脑用ts_backfill不是一个好主意，详解如何根据数据类型选用ts_backfill、group_backfill与to_nan(x, value=0, reverse=true)"
type: forum_insight
permalink: memory/forum_insights/forum_43273417454487_-ts_backfill
item_id: 43273417454487
votes: 0
tags: [forum, high_turnover, low_fitness, low_sharpe]
---

# 无脑用ts_backfill不是一个好主意，详解如何根据数据类型选用ts_backfill、group_backfill与to_nan(x, value=0, reverse=true)

## Observations
- [summary] 在 Brain 上做因子，很多人（包括我本人）处理缺失值都有个下意识的“肌肉记忆”：看到覆盖率不够，顺手就甩一个
`ts_backfill(x, 252)`
上去。

跑一下回测，换手率（Turnover）大幅降下来了，夏普比率（Sharpe）看着也挺平滑，甚至还能跑出一个看似不错的 Fitness。但如果真把持仓拆开看，或者放到样本外（OS）去观察，往往会发现全是“鬼故事”：

上个月发生的一次新闻利好，到现在居然还在天天买入；

很多未被卖方覆盖的小盘股，因为历史残留值被强行推到了截面排名的前列；

甚至有些快要暴雷、常年停牌的票，还在凭着两年前的数据贡献虚假的 Alpha 权重。

说到底，
缺失值（NaN）在量化里从来不是一个纯粹的代码 Bug，而是数据在物理世界中生成机制（DGP）的如实反映

`ts_backfill`
、
`group_backfill`
和
`to_nan(x, value=0, reverse=true)`
这三个算子，表面上都在解决“补全数据”的问题，但底层的数学假设和适用场景完全不是一回事。如果用错了场景，偷懒省下的功夫，会在vf和combine更新时追悔莫及。

一、 先把这三个算子的底层逻辑拆透

在决定怎么选之前，先把平台在底层到底做了什么搞清楚。

1.
`ts_backfill(x, lookback=d, k=1)`

这个算子本质是
沿时间轴的末次值结转（LOCF）

它只看单只股票自己的历史：如果今天这只股票是
`NaN`
，它就会往前回溯
`d`
天，只要在窗口期内找到过哪怕一个有效值，就直接把最近那个值复制给今天。

它的潜台词是
：“这家公司的某种状态没有变，上一次测量的结果依然是今天的有效状态。”

它的代价是
：它会把个股过去特有的噪音毫无保留地一路带到现在。如果在长达几十天里根本没有新信息流入，它依然会输出一个恒定且陈旧的信号。

2.
`group_backfill(x, group, d, std=4.0)`

这个算子走的是
截面同侪均值替代
的路线。

如果某只股票今天缺失，它不会翻这只股票自己的老黄历，而是去看同一
`group`
（比如
`subindustry`
或
`industry`
）里的其他同行，计算全行业所有股票在过去
`d`
天内的
Winsorized 均值
（默认剔除 4 倍标准差以外的极端值），拿这个行业基准值填进来。

它的潜台词是
：“我们对这家公司目前一无所知，但它既然在这个行业，假设它表现平庸、跟随行业大盘，是最稳妥的估计。”

它最漂亮的地方在于和截面中性化的配合
：如果你后面接了
`group_neutralize(..., group)`
，这些被行业均值填上的股票，由于自身得分恰好等于行业均值，中性化后的残差就精准等于 0。也就是说，
它们既留在股票池里参与了计算，又不会在行业内部产生任何乱七八糟的主动下注

3.
`to_nan(x, value=0, reverse=true)`

这个算子好像平台上分享的较少，但它在处理另类数据时几乎是神技。

`to_nan`
默认是把指定的值变回 NaN（
`reverse=false`
）；但一旦把
`reverse=true`
打开，它的行
- [code_template] `ts_backfill(x, 252)`
- [code_template] `ts_backfill(x, lookback=d, k=1)`
- [code_template] `group_backfill(x, group, d, std=4.0)`
- [code_template] `group_neutralize(..., group)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
