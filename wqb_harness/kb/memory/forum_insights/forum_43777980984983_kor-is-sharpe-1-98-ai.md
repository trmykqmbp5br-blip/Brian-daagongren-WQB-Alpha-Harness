---
title: "KOR｜IS Sharpe 1.98：我让 AI 先解释一个减号，再研究价格和业绩新闻"
type: forum_insight
permalink: memory/forum_insights/forum_43777980984983_kor-is-sharpe-1-98-ai
item_id: 43777980984983
votes: 0
tags: [forum, high_turnover, low_fitness, low_sharpe, concentrated_weight, low_margin]
---

# KOR｜IS Sharpe 1.98：我让 AI 先解释一个减号，再研究价格和业绩新闻

## Observations
- [summary] 这次分享一条 KOR 的 NEWS + PV Alpha。

它没有很长的表达式，但里面有几个地方特别容易讲错：把最低价的标准差当成下行波动率，把新闻回填当成情绪平滑，或者看到价格项减去新闻项，就解释成“识别价格与基本面的背离”。

我更愿意先把这些解释放一边，让 AI 回答一个具体问题：

按照这条表达式，什么样的股票会得到更高分？这个方向，和我想研究的经济假设是否一致？

先放当前版本的 IS 结果：

Sharpe

Fitness

Turnover

Returns

Drawdown

Margin

1.98

1.90

6.10%

11.56%

7.33%

37.93 bps

模拟设置为
KOR / TOP600，Delay 1，Decay 20，Truncation 0.08，Subindustry 中性化
；Pasteurization、NaN Handling、Max Trade 为 On，Max Position 为 Off。下面讨论的就是这一版，不把它和其他设置下的结果混在一起。 image(1) image

一、我先让 AI 解释：这里的
`low`
，究竟在描述什么？

第一条信息来自：

`low`

字段定义是
每日最低价
。注意，这是每天各自的最低价，不是某个窗口内的历史最低点。 image(3)

我先加这一层：

`price_d
- [code_template] `ts_std_dev(low, 60)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
