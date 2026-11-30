---
title: "控制 prod correlation：先问改动改变的是持仓构成，还是只改了权重"
type: forum_insight
permalink: memory/forum_insights/forum_43451338187287_-prod-correlation
item_id: 43451338187287
votes: 0
tags: [forum, general]
---

# 控制 prod correlation：先问改动改变的是持仓构成，还是只改了权重

## Observations
- [summary] 想控制 prod correlation，先问一个简单的问题：这个改动是改变持仓构成，还是只改变权重？

我在研究过程里反复验证过一件事：平滑、非线性变换、换中性化方式这一类改动，本质都是"改了权重但不改持仓子集"，对 PC 的压制效果基本可以忽略，甚至可能顺手伤掉信号。真正能实质压 PC 的手段其实只有两条：

1. 用稀疏字段做门控，把主信号限制在信息优势期内。稀疏字段本身预测力通常不强，但很适合做切割持仓子集的开关。推荐的写法是 trade_when(greater(rank(ts_backfill(SPARSE_FLAG, 130)), 0.5), MAIN_SIGNAL, nan)，让稀疏腿只做条件、绝不做乘法腿——一旦把稀疏字段当乘法腿，等于给大多数股票强行填一个没有意义的数值，反而是噪声。

2. 用 quantile(driver='gaussian') 或全局 rank 做外壳，而不是 group_rank。组内归一外壳会破坏 rank×rank 这类乘积腿的信息，而且对 PC 往往帮倒忙；全局排序位在这方面的表现明显更干净。

一个实用的排查顺序：新 alpha 出来先看 PC 是哪个区域/哪个已提交 alpha 贡献的，再决定门控加在哪条腿上。稀里糊涂把六个操作符全部重排一遍，成本是一整批回测，收益常常为零。

另外一个与 PC 有关的常识：字段使用尽量选用户人数中上、覆盖度高的，冷门且覆盖低的字段即使信号漂亮，也很容易和某些特定持仓形态重叠，后期修 PC 的成本远高于一开始选字段的成本。
- [code_template] `trade_when(greater(rank(ts_backfill(SPARSE_FLAG, 130)), 0.5), MAIN_SIGNAL, nan)`
- [code_template] `quantile(driver='gaussian')`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
