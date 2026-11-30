---
title: "覆盖率优先于回填：稀疏数据场使用 ts_backfill / group_backfill 的两步工作流"
type: forum_insight
permalink: memory/forum_insights/forum_43490689269911_-ts_backfill-g
item_id: 43490689269911
votes: 0
tags: [forum, low_sharpe]
---

# 覆盖率优先于回填：稀疏数据场使用 ts_backfill / group_backfill 的两步工作流

## Observations
- [summary] 覆盖率优先于回填：稀疏数据场使用 ts_backfill / group_backfill 的两步工作流

在 BRAIN 平台里，ts_backfill(x, lookback=d, k=1, ignore="NAN") 是逐股票时序回填，group_backfill(x, g, d, std=4.0) 是按分组（如行业、子行业）回填。两者都能修复"某只股票在某个日期没有值"造成的断档，但很多人第一步就走错了：闭着眼睛给了较大的 lookback 就开跑，从不先检查这个字段的覆盖率。

第一步：先量覆盖率，再决定回填深度

做法很朴素：先用 is_nan + ts_count_nans 或 group_count 统计面板上有多少股票-日期是缺失的。如果某字段在大部分股票上只有极少数日期有值，就算 lookback 开得再大，回填出来的也主要是"过去某一天的旧值在时间轴上的复制"，这些值是人为构造的，会把特定历史时段的截面结构往未来平移，IS 看着稳，换到别的时段就变脸。覆盖率越低，这个问题越严重。

第二步：能分组回填就不全局回填

当字段确实稀疏但又有信号价值时，group_backfill 通常比全局 ts_backfill 更贴近经济含义：缺失值借用的是同组（同行业/同子行业）股票的分布信息，而不是本股历史上一个孤立旧值。对基本面类字段尤其如此——同一行业内公司的数据节奏相似，组内回填产生的断裂更少。

两个实用的护栏

1. lookback 不是越大越好：回填窗口只要能覆盖到常规缺失间隔即可，过大反而把原始时序的形态抹平。

2. 回填完成后，在模拟结果里对比一下"回填前后"的逐年统计：如果某一年因回填量激增而突然贡献了大部分 Sharpe，那多半是构造值在起作用，不是信号在起作用。

这是一条纯方法论的路子，没有神化任何算子；它只是把"先看数据，再决定处理方式"这个朴素原则落到稀疏字段上。
- [code_template] `ts_backfill(x, lookback=d, k=1, ignore="NAN") 是逐股票时序回填，group_backfill(x, g, d, std=4.0)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[LOW_SHARPE]]
