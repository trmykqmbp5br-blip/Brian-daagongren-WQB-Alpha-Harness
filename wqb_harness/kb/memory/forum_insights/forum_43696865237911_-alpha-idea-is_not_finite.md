---
title: "【Alpha Idea】给一个 is_not_finite 因子做'尸检'：它一次 INF 都没见过，真正数的是'这只股票上市多久了'——KOR 缺失值计数 1.46 的三层拆解（59 次同设置回测）"
type: forum_insight
permalink: memory/forum_insights/forum_43696865237911_-alpha-idea-is_not_finite
item_id: 43696865237911
votes: 0
tags: [forum, high_turnover, low_fitness, low_sharpe, low_sub_universe_sharpe, low_2y_sharpe, low_margin]
---

# 【Alpha Idea】给一个 is_not_finite 因子做"尸检"：它一次 INF 都没见过，真正数的是"这只股票上市多久了"——KOR 缺失值计数 1.46 的三层拆解（59 次同设置回测）

## Observations
- [summary] 区域 / 延迟 / 类型：
KOR · TOP600 · D1 · Regular Alpha（Power Pool Alpha）
数据集：
intraday_pv_feats（单数据集，1 个字段
`corr_high_price_with_volume`
）
已提交 alpha：
`akb1ArPw`
—— Sharpe 1.46 / Fitness 1.26 / Turnover 6.33% / Margin 29.4bp / 2Y Sharpe 2.10 / Sub-universe Sharpe 1.28 / Investability Sharpe 1.45
ppa_failed_count = 0，
ra_failed_count = 1
（LOW_SHARPE：1.46 < 常规门槛 1.58，作为 Power Pool Alpha 提交），Production Correlation = 0.65，Self Correlation = 0.40
金字塔：
KOR/D1/PV（倍率 1.4）

`reverse(group_rank(ts_sum(is_not_finite(corr_high_price_with_volume), 504), subindustry))`

4 个算子，其中
`is_not_finite`
是平台上很冷门的算子。提交时我的研究笔记是这么写的：

"is_not_finite 504 > is_nan 252/504（1.46 vs 1.37/1.38）—— INF 事件（除零：区间内价格/量恒定）也是微观结构崩溃信号。"

这句话听起来很有道理，但
几乎每个字都是错的
。这篇帖子是这条 alpha 的尸检报告：59 次同设置回测、20 多个探针，一层一层剥开"缺失值计数"这个量，最后发现它数的主要是一件和微观结构毫无关系的事：
这只股票在过去两年里有多少天还没上市。

比起一个漂亮的故事，我觉得这个过程更值得分享。
任何
`ts_sum(is_nan(x), W)`
类的因子，在解释之前都应该先做这样一次拆解。

一、核心 Idea：缺失本身是信息，但你得先知道"缺的是什么"

1.1 灵感来源

BRAIN 官方 Tips 里有一条"用 NaN 做事件检测"：数据缺失不是噪声，而是某件事发生了的痕迹。

`corr_high_price_with_volume`
的字段描述是："日内各时段最高价与成交量的 Pearson 相关系数，按日聚合"。Pearson 相关在分母为 0 时无定义，也就是
日内价格或成交量完全不变
的时候。

于是最初的假设是：一只股票在两年里有多少天出现"日内价格/成交量完全不动"，就近似于它经历了多少次
涨跌停封板、停牌、流动性枯竭
。这类股票是"交易机制出故障"的股票，做空它们。

文献上能找到的对应物：

Lesmond, Ogden & Trzcinka (1999,
RFS
)
：零收益天数是交易成本 / 流动性的代理。

Amihud (2002)
：流动性差的股票有
流动性溢价
，未来收益更
高

Bali, Cakici & Whitelaw (2011,
JFE
)
：极端涨幅（MAX）股票像彩票，未来收益更低。

注意前两条和我的方向是
冲突
的：如果缺失天数代理的是流动性差，那么流动性溢价应该让这些股票涨得更好，而不是更差。这个矛盾是这次尸检的起点。
- [code_template] `group_rank(ts_sum(is_not_finite(corr_high_price_with_volume), 504), subindustry))`
- [code_template] `ts_sum(is_nan(x), W)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
