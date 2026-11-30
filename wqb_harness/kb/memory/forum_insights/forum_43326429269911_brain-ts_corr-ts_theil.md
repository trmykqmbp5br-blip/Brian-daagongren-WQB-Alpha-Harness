---
title: "Brain 四大时序算子深度解析ts_corr、ts_theilsen、ts_vector_neut、ts_vector_proj 用法全解"
type: forum_insight
permalink: memory/forum_insights/forum_43326429269911_brain-ts_corr-ts_theil
item_id: 43326429269911
votes: 0
tags: [forum, self_correlation]
---

# Brain 四大时序算子深度解析ts_corr、ts_theilsen、ts_vector_neut、ts_vector_proj 用法全解

## Observations
- [summary] 玩 WQ Brain 因子挖掘，绝大多数人都会混淆
时序滚动算子
的逻辑，尤其是向量中性、向量投影、相关系数、稳健斜率这四个高频双变量算子。

今天深度拆解
ts_corr、ts_theilsen、ts_vector_neut、ts_vector_proj
四个核心算子，讲透底层逻辑、使用场景、实操技巧和高频误区，全程无冗余代码，纯干货用法解析。

一、通用核心参数约定（四个算子通用）

所有带
ts_
前缀的算子，均为
个股独立时序滚动计算
，而非单日截面计算，这是最核心的底层逻辑！

参数统一规则：

x
：目标信号序列（自变量）

y
：对标/对冲信号序列（因变量）

d
：回溯滚动窗口天数（必须为正整数）

输出结果：与输入数据维度一致，每只股票独立在过去 d 日窗口内完成计算，逐日滚动更新。

二、四大算子逐一深度解析

1、ts_corr(x, y, d) 时序皮尔逊相关系数

核心定义
：在单只股票过去 d 个交易日窗口内，计算 x 信号与 y 信号的线性相关程度。

输出值域
：[-1, 1]
- [code_template] `ts_corr(x, y, d)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[SELF_CORRELATION]]
