---
title: "【经验分享】MEA地区高级算子探索篇：ts_entropy"
type: forum_insight
permalink: memory/forum_insights/forum_41732813691287_-mea-ts_entropy
item_id: 41732813691287
votes: 0
tags: [forum, low_sharpe, low_sub_universe_sharpe]
---

# 【经验分享】MEA地区高级算子探索篇：ts_entropy

## Observations
- [summary] 一、为什么写这篇？

`ts_entropy`
是我之前一直忽略的算子。直觉上觉得它跟
`ts_kurtosis`
、
`ts_moment`
这类"高阶统计量"属于一类——看着高大上，实战中用处有限。但这次在 MEA 上系统性跑了一圈，结果远远超出预期。

选择 MEA 的原因很简单：
计算量小，迭代快
。相比 USA 动辄几分钟的模拟，MEA 几十秒就跑完，非常适合做算子的快速原型验证。这篇帖子记录了完整的探索过程，希望能给对高级算子感兴趣的道友一些启发。

二、起点：一个 Binary Flag 居然有 Sharpe

一切从一个最简单的 alpha 开始：

`ts_entropy(meets_min_volume_30k_flag, 252)`

`meets_min_volume_30k_flag`
是一个 binary 字段（0/1），表示某只股票当日是否达到最低 3 万股的成交量门槛。

起初我怀疑这玩意儿能不能出信号——输入只有 0 和 1，能有多少信息量？结果出乎意料：

表达式

IS Sharpe

TO

`ts_entropy(30k_flag, 252)`

-1.82

0.019 ✅

`-ts_entropy(30k_flag, 252)`

+1.82

0.019 ✅

不只有信号，取负号后 Sharpe 1.82，全部检查通过。

二进制输入的 entropy 在算什么？

对于只取 0 和 1 的序列，直方图只有两个桶，entropy 退化为二元熵函数：

`H = -p·log₂(p) - (1-p)·log₂(1-p)`

p = 过去 252 天里 flag=1 的比例。当一只股票刚好在门槛边缘摇摆（p≈0.5），entropy 最高；始终达标或始终不达标时，entropy 趋近 0。

说人话：
ts_entropy(binary_flag, 252) 度量的是"这只股票在门槛附近的犹豫程度"。

经济直觉——流动性不稳定的折价

正向信号是
Long 低熵 / Short 高熵
，也就是
流动性状态稳定的股票跑赢流动性不稳定的股票

低熵
：无论是一直达标的大票还是一直不达标的小票，流动性状态是可预期的。投资者不需要为"意外"买单。

高熵
：股票刚好卡在 30k 门槛边缘，流动性时有时无。这种摇摆往往是基本面边缘化、机构关注度忽高忽低的信号。在 MEA 这种流动性分层明显的市场，
流动性状态的稳定性本身就是一种质量信号
——不稳定不是因为活跃，是因为边缘化。

这里要强调的是：
这不是一个风险补偿故事。
高风险（流动性不确定）并没有带来高回报，恰恰相反，它带来了持续的负贡献。

三、用原始 volume 复现——结果截然不同

既然 30k binary flag 有效，直接用
`volume > 30000`
造一个呢？
- [code_template] `ts_entropy(meets_min_volume_30k_flag, 252)`
- [code_template] `ts_entropy(30k_flag, 252)`
- [code_template] `ts_entropy(binary_flag, 252)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[LOW_SHARPE]]
