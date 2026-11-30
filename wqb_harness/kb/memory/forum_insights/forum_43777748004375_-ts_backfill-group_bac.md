---
title: "稀疏数据集的心得：ts_backfill 与 group_backfill 的正确用法"
type: forum_insight
permalink: memory/forum_insights/forum_43777748004375_-ts_backfill-group_bac
item_id: 43777748004375
votes: 0
tags: [forum, high_turnover]
---

# 稀疏数据集的心得：ts_backfill 与 group_backfill 的正确用法

## Observations
- [summary] 做稀疏数据集（月度更新的基本面、调查、情绪类字段）时，我最常用也最推荐的两个算子是
ts_backfill
和
group_backfill
。它们在很多提交规则里是
不计数
的算子——意思是不占用你的算子配额，这给了回填操作非常大的自由度。这篇说说我怎么用它们，以及什么时候不该用。

为什么要回填

月度字段在日频上绝大多数是缺失值。如果你直接拿这样的字段去做 ts_delta、rank 这类算子，信号会在没数据的日子里直接消失，回测里表现出来就是覆盖率低、有效名字少。回填的意义是把上一个有效值向前延续，让信号在两次更新之间保持"在仓"，而不是把这段窗口白白空掉。

两个回填算子的分工

1. ts_backfill(x, d, k=1, ignore="NAN")：按时间序列把每个股票自己的历史值向前填，适合处理"这个股票曾经有值、最近缺失"的情况。参数里的 lookback 窗口要覆盖字段的实际更新周期，月度字段通常用 60 上下。

2. group_backfill(x, g, d, std=4.0)：按分组把同一组（比如同行业）内其它股票的值填过来，适合"这个股票从来没有值、但同类股票有"的情况。std 参数是校验离群用的——回填值如果和组内均值偏离太大，宁可保持缺失，也不要引入一个明显不对的值。

配合 rank 用的效果最好

回填之后紧接着做一次截面归一（rank 或者 group_rank），能让回填引入的"陈旧值"和新鲜值在截面上的相对顺序保持一致，而不是让陈旧值占据绝对量级。我在多个稀疏字段上的经验是：ts_backfill 再接 rank，覆盖率能接近完整，信号有效性通常比直接用 add(..., filter=true) 处理缺失更稳。

什么时候不要回填

事件类字段不要机械回填——比如某只股票发生了并购事件，事件值本身不该向前延续；回填只适用于"连续观测量的水平值或特征值"。另外，回填之后的信号记得检查换手：回填会让持有期变长，换手率自然会降，这是期望的行为，但如果降太多（低于正常交易区间），说明窗口太长，需要缩短 lookback。
- [code_template] `ts_backfill(x, d, k=1, ignore="NAN")`
- [code_template] `group_backfill(x, g, d, std=4.0)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
