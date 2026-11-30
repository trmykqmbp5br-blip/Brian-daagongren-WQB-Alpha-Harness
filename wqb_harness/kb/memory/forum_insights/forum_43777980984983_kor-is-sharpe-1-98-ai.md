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

`price_dispersion = ts_std_dev(low, 60) / low;`

我不会把它直接命名成“下行风险”。

原因很简单：这里计算标准差的对象，是过去60日的
最低价水平序列
，不是每日收益率，也没有只挑选负收益。因此，它不是通常意义上的收益波动率，更不是半方差或尾部损失。

我的第一段提示词会是：

不要因为输入叫 low，就把输出写成下行风险。请区分价格水平的离散程度、收益率波动和负收益风险。再解释，用当前 low 作分母，究竟改变了什么。

我对这一步的定位，是
用当前价格尺度衡量近期最低价序列的离散程度

这里有两个值得拆开的性质。

首先，它不只是简单偏好低价股。假如整个窗口的价格统一乘以正数
\(c\)
，标准差和当前价格也都会乘以
\(c\)
，这个比值保持不变：

其次，分母用的是
当前值
，不是窗口均值，这会让价格路径的终点参与计算。

我会让 AI 做一个小例子。为了方便展示，先把60个观测缩成5个：

`路径甲：80、85、90、95、100
路径乙：100、95、90、85、80`

两组包含同样的数值，所以标准差相同。但甲的分母是100，乙的分母是80。

因此，乙的比值是甲的
1.25倍
- [code_template] `ts_std_dev(low, 60)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
