---
title: "【Alpha 灵感】我的第一份 Spectacular Alpha！"
type: forum_insight
permalink: memory/forum_insights/forum_41435240226199_-alpha-spectacular-alph
item_id: 41435240226199
votes: 0
tags: [forum, high_turnover, low_fitness, low_sharpe]
---

# 【Alpha 灵感】我的第一份 Spectacular Alpha！

## Observations
- [summary] 接触 WQ一周了，之前几个 alpha 不是 Fitness 太低就是 Turnover 炸，最好的也就混了个 Good。这次终于出了一个 Spectacular，写个帖子记录一下整个迭代过程，希望对同样在摸索的朋友有点启发。

起点：关于 "影线" 的直觉

某天看 K 线图的时候突然想到一个事儿：当上影线特别长（high 远高于 close），意味着盘中冲高回落，卖方力量强；反之，下影线长（close 远高于 low）意味着买方接住了。那是不是可以用 high/close 和 close/low 这两个比值来刻画这种信息？

第一个想法很简单，直接用比值本身：

`high / close`

回测一下看看。

结果惨不忍睹：Sharpe -0.08，Fitness -0.02，Turnover 50.90%。Sharpe 和 Fitness 双双为负，可以说是毫无预测力。而且 Turnover 高达 50%+，说明单日 high/close 比值波动很大，信号一天一个样，根本稳不住。单日影线信息基本就是噪音。

第一次加强：把 "影线" 累加起来

单日影线噪音太大。我觉得如果连续多日都在冲高回落，那信号应该强得多。于是用 ts_product 把 20 天的比值连乘起来 —— 连乘比求和更敏感，只要有一天比值特别大，信号就会被放大。

`ts_product(high / close, 20)`

Turnover 确实降下来了，8.55%，非常低，说明 ts_product 降换手的效果立竿见影。但 Sharpe 和 Fitness 反而更差了：Sharpe -1.06，Fitness -1.76，比第一版还惨。

仔细一想，两个问题同时存在：

方向反了：连乘积越大 → 影线越长 → 偏空信号，但表达式没有取反，所以做多的是影线最长的股票，Sharpe 直接负到 -1.06。

极端值失控：ts_product 连乘 20 天，数值呈指数级增长，截面分布严重偏态，几个极端值就主导了整个排名，把信号质量彻底破坏。

第二次加强：双重改进

两个改进同时上：

加 zscore 标准化：把连乘结果做截面标准化，让信号分布更均匀，去掉极端值的干扰。

不只盯 high/close，三条线一起看：

high /close —— 上影线强度

close /low —— 下影线强度

high /low —— 全日振幅（波动剧烈程度）

三个维度捕捉的是不同角度的信息，组合起来应该比单一维度稳。

于是变成：

`zscore(-ts_product(high / close, 20)) + zscore(-ts_product(close / low, 20)) + zscore(-ts_product(high /`
- [code_template] `ts_product(high / close, 20)`
- [code_template] `zscore(-ts_product(high / close, 20)) + zscore(-ts_product(close / low, 20))`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
