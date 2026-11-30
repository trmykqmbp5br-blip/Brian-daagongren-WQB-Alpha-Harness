---
title: "last_diff_value 怎么用？从三组同字段对照看优化方向与失效条件"
type: forum_insight
permalink: memory/forum_insights/forum_43849213365015_last_diff_value
item_id: 43849213365015
votes: 0
tags: [forum, high_turnover, low_sharpe, low_margin]
---

# last_diff_value 怎么用？从三组同字段对照看优化方向与失效条件

## Observations
- [summary] `last_diff_value`
很容易被当成“降低换手的小技巧”，也容易被误认为是变化量。下面通过几组使用前后的同字段对照，讨论它到底改变了什么，以及怎样判断这种改变是否值得保留。

每组完整模拟设置一致，公式只增加一层
`last_diff_value`
；蓝色是未使用版本，绿色是使用后版本。8 组历史配对中，IS Sharpe 3 组提高、5 组下降，下面选取改善、权衡和退步各一例。

先弄清：返回的是旧值，不是变化量

`last_diff_value(x,d)`

它寻找回看窗口内最近一个与当前
`x`
不同的值。
`d`
是搜索上限，不是固定滞后天数，也不是保持仓位的天数。假如
`x`
从 100 变成 103，随后一直是 103，只要窗口还能找到 100，返回的就仍是 100。

因此两种写法的经济含义不同：

`rank(last_diff_value(x,63))`

这是对上一个不同状态进行排序。

`rank(subtract(x,last_diff_value(x,63)))`

这才是对“当前值相对上一个不同值的变化”进行排序。后者可能连续多天保持非零，不是只在更新日触发一次的事件脉冲。下面三组历史案例都属于前一类用法或其嵌套形式，不构成后一条修订幅度公式的效果证明。

案例一：分析师上修数量——表现改善，但要与简单平滑比较

字段
`anl_X`
的目录含义是参与一致预期的分析师中，上调预测的数量。这里先对向量字段取均值，再比较：

`Before: rank(vec_avg(anl_X))
After: rank(last_diff_value(vec_avg(anl_X),63))`

同样的 GBR/TOP700 设置下，IS Sharpe 从 −0.02 升至 0.33，2Y 从 −0.24 升至 0.55，换手从 44.48% 降至 9.02%，回撤从 50.77% 降至 19.46%。改善是真实记录中的现象，但 0.33 的 Sharpe 仍弱，不能称为合格 Alpha。

更有信息量的是同设置的均值对照：
`rank(ts_mean(vec_avg(anl_X),63))`
已有 0.31 的 Sharpe、3.38% 的换手和 11.90 bp 的 Margin；
`last_diff_value`
对应为 0.33、9.02% 和 4.32 bp。它的 2Y 和回撤较好，但收益与交易效率没有全面胜出。

优化方向：
对跳动较多的计数类输入，可以把“前一个不同状态”作为候选表示，但必须同时保留原值和简单平滑对照。只有相较这些控制组也有稳定增量，才有理由保留这个处理。

案例二：在变换后的信号上使用——更平稳与更高收益可能需要取舍

这一组字段为
`mdl_X`
：

`Before: ts_rank(rank(mdl_X),252)
After: last_diff_value(ts_rank(rank(mdl_X),252),20)`
- [code_template] `rank(last_diff_value(x,63))`
- [code_template] `rank(subtract(x,last_diff_value(x,63)))`
- [code_template] `rank(vec_avg(anl_X))`
- [code_template] `rank(last_diff_value(vec_avg(anl_X),63))`
- [code_template] `rank(ts_mean(vec_avg(anl_X),63))`
- [code_template] `ts_rank(rank(mdl_X),252)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
