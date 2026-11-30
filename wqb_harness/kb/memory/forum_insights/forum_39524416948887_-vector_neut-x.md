---
title: "通俗易懂，从另一个角度理解一下方法vector_neut(x, y)、ts_vector_neut(x, y, d)、ts_vector_proj(x, y, d)"
type: forum_insight
permalink: memory/forum_insights/forum_39524416948887_-vector_neut-x
item_id: 39524416948887
votes: 0
tags: [forum, self_correlation]
---

# 通俗易懂，从另一个角度理解一下方法vector_neut(x, y)、ts_vector_neut(x, y, d)、ts_vector_proj(x, y, d)

## Observations
- [summary] 核心类比：用“老师教学生”来理解

想象一下，x是一个学生的总成绩，y是这位学生的数学成绩。

1.
vector_neut(x, y)​

就像是在全年级进行一次统考后，学校想看看每个学生“除去数学天赋后的真实综合能力”。

1.1
怎么做：

学校用全年级所有学生的数据做一个分析，发现总成绩和数学成绩之间存在一个普遍规律（比如，总成绩 ≈ 0.5 + 0.8 * 数学成绩）。然后，用这个规律去预测每个学生的“预期总成绩”，再用他的实际总成绩减去这个预期总成绩，得到的差值就是“数学中性化后的能力分”。

1.2结果：

这个差值高的学生，意味着他的综合能力超出了他数学水平应有的表现（可能文科或其它科特别强）。这个操作剥离了数学成绩对总成绩的共性影响，让我们能在同一数学水平线上比较学生的其他能力。

2.
ts_vector_neut(x, y, d)​

就像是跟踪一个学生在一段时间内（比如过去10次考试）的表现，想看他最近一次考试的总成绩，有多少是“超常”或“失常”发挥。

2.1怎么做：

分析这个学生过去10次考试，找出他个人总成绩和数学成绩之间的规律（比如，我的总成绩 ≈ 0.2 + 1.1 * 我的数学成绩）。然后用这个他个人的规律去预测他最近一次考试的“预期总成绩”。用实际总成绩减去预期总成绩，得到“本次考试的异常分”。

2.2结果：

这个异常分衡量了该学生本次表现是符合他个人历史规律，还是出现了偏离。这个操作剥离了该生个人特质（数学能力）对其成绩的固有影响，捕捉其表现的异常波动。

3.ts_vector_proj(x, y, d)​

则像是反过来，我们想知道这个学生最近一次的总成绩中，有多少是“由他的数学能力所贡献的稳定部分”。

3.1
怎么做：

同样用他过去10次的个人规律，但这次我们不减掉，而是直接计算那个预期总成绩（0.2 + 1.1 * 他本次的数学成绩）。

3.2
结果：

这个预测值就代表了，基于他以往的规律，他本次数学成绩“应该”带来的总成绩是多少。这个操作提取了总成绩中可由数学成绩稳定解释的部分。
- [code_template] `ts_vector_neut(x, y, d)、ts_vector_proj(x, y, d)`
- [code_template] `vector_neut(x, y)`
- [code_template] `ts_vector_neut(x, y, d)`
- [code_template] `ts_vector_proj(x, y, d)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[SELF_CORRELATION]]
