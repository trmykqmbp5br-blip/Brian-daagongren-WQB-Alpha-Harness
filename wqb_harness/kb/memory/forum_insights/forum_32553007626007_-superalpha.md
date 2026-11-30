---
title: "【SuperAlpha灵感】因子择时模型"
type: forum_insight
permalink: memory/forum_insights/forum_32553007626007_-superalpha
item_id: 32553007626007
votes: 0
tags: [forum, self_correlation]
---

# 【SuperAlpha灵感】因子择时模型

## Observations
- [summary] 文献参考：

1. 《
基于趋势和拐点的市值因子择时模型》

概述：
本贴将该报告中的精华部分摘出来，结合Brain提供的字段，供大家在SAC比赛时使用。本文主要参考了十类拥挤度指标介绍，并将可以在Brain上使用的
动量之差、成交额之比、波动率之比和配对相关性之差
进行了一些简化及复现。

提示：

1.
本贴的逻辑和研报逻辑不同。主要是因为前提假设是Brain上的alpha均是具备正向预测能力，而报告中的市值因子是可以存在下跌的情况的。换而言之，Brain上的alpha尽量不要做空（因为可能出现的情况是短期大幅失效、长期小幅稳定有效，如果为了一些极端事件去调整，那很容易出现过拟合），而市值因子可以做空，以上是前提假设。

2.
在该假设的基础上，不建议不交易某个alpha或者配负向的权重，因此传统的择时因子框架可能不起效果。具体来说：在制作择时因子时，我们会使用门限测试（像报告中提到那样），首先对时序因子进标准化，时序标准化可以使用ts_zscore或者ts_rank，我们这里为了方便使用ts_rank，如果当前rank大于0.9，我们认为这个信号非常强烈，所以我们会进行开仓；做空时也一样，如果rank小于0.1，我们认为负向信号非常强烈，我们会进行做空。由于前提假设为Brain上的alpha都是具备正向预测能力的，所以不建议使用这类的表达式，假设我们通过因子动量筛选

`stats = generate_stats(alpha); alpha_mom = ts_sum(stats.returns,60); mom_rank = ts_rank(alpha_mom,500); if_else(mom_rank>0.9,1,if_else(mom_rank<0.1,-1,0))`

这样虽然符合一般择时因子的逻辑，但在一堆有正向预测能力的alpha中不推荐这样做。

3.

1和2我经过了大量的测试，保证结果在一定程度上合理（以上结论会和select到的不同alpha池有关联，不同的alpha池具备不同的表现，可能会使上述结果不成立）；因此，后文提供了连续性的赋值方式

4.
因子择时和择时因子不是一回事，前者是对“因子”这类对象进行择时（赋权），后者强调了“择时”这种方法，媒介是“因子”。将思路嫁接到Combo上，我们需要制作新的combo表达式（择时因子）对alpha（每个alpha可以视为一个投资标的）进行择时

5
. 本文仅提供一些思路，笔者也在不断摸索。本文的表达式不一定能beat等权组合，SA最重要的是如何Select，其次才是在Combo表达式。选到的alpha质量决定着SA的下限，而Combo只能起到锦上添花的作用。

6.
本文后续介绍到的combo表达式部分逻辑和研报有差异，这是在预期内的。根据每个alpha池的性质不同，呈现的结果会有差异。正如动量因子在USA是正向的，在CHN是反向的。

正文：

1. 因子动量

预期假设：过去一段时间表现较好的alpha，在未来也会更好。(这里选用了)

`stats = generate_stats(alpha); mom = ts_ir(stats.returns,60); ts_rank(mom,500)`

2. 因子成交额之比

预期假设：过去一段时间交易额过多的alpha，说明alpha所对应的标的关注较多，关注较多时可以相当于“有效市场”，其中的利润很难赚取，那么alpha的预测能力的衰减就会加重。

`tv = ts_mean(stats.trade_value,60); tv_crowd = tv/ts_delay(tv,60); ts_rank(-tv_crowd,500)`
- [code_template] `ts_sum(stats.returns,60)`
- [code_template] `ts_rank(alpha_mom,500)`
- [code_template] `if_else(mom_rank>0.9,1,if_else(mom_rank<0.1,-1,0))`
- [code_template] `ts_ir(stats.returns,60)`
- [code_template] `ts_rank(mom,500)`
- [code_template] `ts_mean(stats.trade_value,60)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[SELF_CORRELATION]]
