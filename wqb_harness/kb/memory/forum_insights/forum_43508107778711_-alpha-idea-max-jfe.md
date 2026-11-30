---
title: "【Alpha Idea】彩票偏好与MAX效应：把一篇JFE经典论文搬进BRAIN的完整复现"
type: forum_insight
permalink: memory/forum_insights/forum_43508107778711_-alpha-idea-max-jfe
item_id: 43508107778711
votes: 0
tags: [forum, low_sharpe]
---

# 【Alpha Idea】彩票偏好与MAX效应：把一篇JFE经典论文搬进BRAIN的完整复现

## Observations
- [summary] 参考论文：
Bali, T. G., Cakici, N., & Whitelaw, R. F. (2011).
Maxing Out: Stocks as Lotteries and the Cross-Section of Expected Returns
. Journal of Financial Economics, 99(2), 427–446.

全文链接（NYU Stern 免费版）：
https://pages.stern.nyu.edu/~rwhitela/papers/max jfe.pdf

本文按【9月主题活动】的 5 个必备 Component 组织，所有回测均为 USA TOP3000、Delay 1、IS 2014–2023 的真实仿真结果，每条都附 Alpha ID，欢迎大家上平台点开核对。

一、核心Idea

灵感来自一篇被引 2300+ 次的 JFE 经典论文。作者观察到一个反直觉现象：
过去一个月里创出"最大单日涨幅"的股票，未来收益反而更低

为什么这个逻辑可能带来超额收益？论文的解释是
彩票偏好（lottery preference）
：有一部分投资者（以个人投资者为主）偏爱"下期可能暴涨"的彩票型股票，这种偏好会把高 MAX 股票的价格系统性推高到基本面之上——买入价被抬贵了，未来收益自然低。而做空这类股票面临借券成本、逼空风险，套利者不敢充分入场，所以错误定价能长期存在。这就是典型的"行为偏误 + 套利限制"异象，和风险模型无关。

更有意思的是，这个效应在现实中"活生生"上演过：2020–2021 年 meme stock 行情里，高 MAX 股票被散户继续爆炒，做空这条腿被打出巨大回撤（我的基线版本最大回撤 49%，见第三部分）——机制先加剧、后回归，反而验证了论文讲的故事。

二、数据处理

数据集：
只用最基础的价量数据（pv1），核心字段就一个
`returns`
（日收益率）。

关键难点——论文的 MAX 在 BRAIN 上怎么算？
论文把 MAX 定义为"过去一个月内的最大单日收益"。我第一反应是
`ts_max(returns, 22)`
，结果平台直接报错：该账号没有
`ts_max`
操作符。

排查操作符清单后发现了一个等价重建方法。平台提供了
`ts_max_diff(x, d)`
，定义为
`x - ts_max(x, d)`
。于是：

`ts_max(returns, d) = subtract(returns, ts_max_diff(returns, d))`

一行恒等式，无损还原滚动最大值。
这是本帖最实用的一个小技巧
：操作符被限制时，先看它的"差分亲戚"能不能倒推。

清洗与标准化：

波动率标准化
：MAX 的量纲是"单日涨幅"，高波动股票天然更容易出现大数值。直接用会把"高波动"和"彩票型"混为一谈。参照论文控制波动率的思路，用
`MAX / ts_std_dev(returns, d)`
度量"相对自身波动的彩票强度"。这一步是整个复现里收益最大的一次处理（回撤 49% → 5.7%，Sharpe 0.36 → 0.75，见下表）。

去极值
：最大值统计量本身就是重尾的，
`zscore`
版本先过
`winsorize(x, std=4)`

无需 backfill：
`returns`
在 TOP3000 里覆盖率极高，不像基本面字段需要
`ts_backfill`

三、实现方式

因子构造（论文忠
- [code_template] `ts_max(returns, 22)`
- [code_template] `ts_max_diff(x, d)`
- [code_template] `ts_max(x, d)`
- [code_template] `ts_max(returns, d) = subtract(returns, ts_max_diff(returns, d))`
- [code_template] `ts_std_dev(returns, d)`
- [code_template] `winsorize(x, std=4)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[LOW_SHARPE]]
