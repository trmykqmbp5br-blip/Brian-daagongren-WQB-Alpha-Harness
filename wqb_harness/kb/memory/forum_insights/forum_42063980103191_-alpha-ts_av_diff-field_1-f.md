---
title: "【ALPHA模版】ts_av_diff(field_1 / (field_2 + 1), window)"
type: forum_insight
permalink: memory/forum_insights/forum_42063980103191_-alpha-ts_av_diff-field_1-f
item_id: 42063980103191
votes: 0
tags: [forum, general]
---

# 【ALPHA模版】ts_av_diff(field_1 / (field_2 + 1), window)

## Observations
- [summary] 经济学含义

该信号首先构建
field_1 / (field_2 + 1)
的相对强弱比率，用于衡量两类相互竞争或相互制约经济变量之间的平衡关系。相比单独使用任一指标，比率能够更准确地反映两者的相对优势及其变化。

随后，对该比率应用
`ts_av_diff(x, window)`
，即计算：

x − ts_mean(x, window)
（均值计算时忽略 NaN）

该操作衡量当前比率相对于其历史平均水平的偏离程度，而不是比率本身的绝对大小，从而突出短期异常变化（abnormal deviation）。当结果为正时，说明当前比率高于历史均值，表明
field_1
相对于
field_2
的优势正在增强；当结果为负时，则说明该相对优势正在减弱。因此，
`ts_av_diff`
能够有效捕捉相对关系的动态变化，而非静态水平。

为什么分母要加1？

在分母中加入
1
是一种常见的
Laplace Smoothing（加一平滑）
方法，其主要作用包括：

避免分母为 0
，防止产生 Infinity 或 NaN。

提高数值稳定性
，保证所有样本都能产生有效信号，提高因子覆盖率（coverage）。

抑制极小分母导致的异常放大效应
，避免少数极端值主导整个因子。

当 field_2 足够大时，+1 的影响几乎
- [code_template] `ts_av_diff(field_1 / (field_2 + 1), window)`
- [code_template] `ts_av_diff(x, window)`
- [code_template] `ts_mean(x, window)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
