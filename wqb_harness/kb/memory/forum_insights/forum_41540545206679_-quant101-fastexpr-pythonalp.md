---
title: "【Quant101】基于FastExpr的高效PythonAlpha架构设计——From Fast to Python Skill"
type: forum_insight
permalink: memory/forum_insights/forum_41540545206679_-quant101-fastexpr-pythonalp
item_id: 41540545206679
votes: 0
tags: [forum, general]
---

# 【Quant101】基于FastExpr的高效PythonAlpha架构设计——From Fast to Python Skill

## Observations
- [summary] 平台目前推出了 PythonAlpha，拓展了因子灵感的表达工具，让大家能更灵活地构造因子信号，但对于没接触过数据科学的小白来说，想要快速上手 PythonAlpha 还是应该从翻译 FastExpr 开始。

平台上已经有很多关于翻译 Fast 表达式的 skill 或者工具了，但我尝试了一下都不太能够匹配我本地的工作流，加上我之前回测了几次，总是遇到回测超时的情况，所以很长一段时间都没有交过 PythonAlpha。

不过最近 PerOp 爆了，为了避免六维进一步爆炸，花了几天时间终于探索出了一套高效的 PythonAlpha 架构，同时将这个过程制作成了 skill，目前效果还不错，同一个表达式，py的效果大概能复刻出fast的90%以上，同时 skill 转换的成功率也极高。

FastExpr 深入分析

首先我们需要来分析下 FastExpr 的本质。

在 FastExpr 的算子中，除了基础的变换、四则运算和逻辑等操作符外，核心的因子信号发生器有两种：截面算子和时序算子。

其中截面算子是在同一个时间节点，在整个投资标的池上进行运算，考虑的是单支股票与整体市场时间的关系，典型的有 rank(*)

而时序算子计算的是单支股票在过去一段时间上的表现，其考虑的是单支股票自身在一段时间内的变动信息，典型的有 ts_rank(*)

所以截面算子只需要最新时间点的一组向量数据，就可以完成计算；而时序算子需要最新时间点往前推T天的矩阵数据，才可以完成计算。

PythonAlpha 回测引擎探索

平台的 PythonAlpha 为了避免因子作弊（用到未来函数），采用的是类似事件驱动的回测引擎，每天都会将最新的数据，以及过去一段时间的切片数据（切片长度可通过 lookback 设置），作为一个矩阵喂给 @alpha 装饰的信号，而我们的信号函数需要返回的是一个向量，是股票池中每只股票的因子值。

探索过 PythonAlpha 的小伙伴应该都发现了，如果 lookback 设置很大，有很大概率因子是跑不出来的，但实际上在 FastExpr 中，只有时序算子才需要传入矩阵，而截面算子只需要最新的向量即可，所以我们可以采用编程中常见的以空间换时间的思路，利用 store 滚动保存需要进行时序计算的组件，这样甚至 lookback 只需要 = 0 都可跑通。

Fast-PythonAlpha Demo

这里举一个例子：

`"""Fast2Python Matrix ------ shape : lookback ✕ instruments instruments → ┌───┬───┬───┬───┐ day t   │  x00 │  x01 │  x02 │  ... │ day t-1 │  x10 │  x11 │  x12 │  ... │ day ... │  ... │  ... │  ... │  ... │ day 0   │  x30 │  x31 │  x32 │  ... │ └───┴───┴───┴───┘ ↓ lookback """ import numpy as np import numpy.typing as npt def ts_mean(matrix: npt.NDArray[np.float32], lookback: int) -> npt.NDArray[np.float32]: return np.nanmean(matrix[-(lookback + 1) :], axis=0, dtype=np.float32) def ts_std_dev(matrix: npt.NDArray[np.float32], lookback: int) -> np`
- [code_template] `ts_mean(matrix: npt.NDArray[np.float32], lookback: int) -> npt.NDArray[np.float32]: return np.nanmean(matrix[-(lookback + 1)`
- [code_template] `ts_std_dev(matrix: npt.NDArray[np.float32], lookback: int)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
