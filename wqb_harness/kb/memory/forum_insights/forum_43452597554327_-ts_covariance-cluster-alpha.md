---
title: "用 ts_covariance 构建 Cluster Alpha：从算子语义到换手控制栈的完整拆解（JPN · 2.8% 换手）"
type: forum_insight
permalink: memory/forum_insights/forum_43452597554327_-ts_covariance-cluster-alpha
item_id: 43452597554327
votes: 0
tags: [forum, high_turnover]
---

# 用 ts_covariance 构建 Cluster Alpha：从算子语义到换手控制栈的完整拆解（JPN · 2.8% 换手）

## Observations
- [summary] 目录
一、为什么选 ts_covariance

二、算子语义：协方差作用在类别标签上量的是什么

三、输入数据与字段约束

四、窗口选择：W_cov 为什么是 50

五、以 ts_covariance 为核的构造管线

六、协方差之后：标准化与中性化

七、换手控制栈：decay / jump_decay / hump

八、Setting 选择与回测结果

九、版本迭代：围绕协方差算子的五步演进

十、ts_covariance 泛化模板

结语

说明：为防抄袭，本文
不公开可直接复现的完整表达式与精确字段标识
；下文用"视角 A/B/C"指代同一数据集下的三套独立聚类字段，参数以符号表示。研究逻辑、算子选型、Setting 理由与回测指标均如实分享。

一、为什么选 ts_covariance

整个 alpha 的信号核心只有一个算子：
`ts_covariance(y, x, d)`
。选它而不是更常见的
`ts_corr`
- [code_template] `ts_covariance(y, x, d)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
