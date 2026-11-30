---
title: "把分布扳回正态：ts_quantile 与分位变换"
type: forum_insight
permalink: memory/forum_insights/forum_43789938152471_-ts_quantile
item_id: 43789938152471
votes: 0
tags: [forum, general]
---

# 把分布扳回正态：ts_quantile 与分位变换

## Observations
- [summary] 把分布扳回正态：ts_quantile 与分位变换

真实数据的分布很少是正态的；而很多后续处理（比如 zscore 的意义、线性模型的假设）都喜欢正态。
`ts_quantile(x, d)`
干的就是这件"扳"的力气活：

它先把 x 在过去 d 天做时序排名（相当于
`ts_rank`
），得到一个 [0,1] 的均匀分位，再用某个分布的反函数（默认高斯）把 [0,1] 映射回实数轴。合成效果就是：不管原始分布多歪，输出的边际分布都被"拉"向正态。

这有什么实际价值：

输出更干净
。高斯映射把中间挤密、把两头拉开，极端值不再聚在尾巴上，后续标准化和回归都更稳。

与 rank 配合出"量级感"
。rank 丢掉了幅度，ts_quantile 在换回幅度的同时保留了排序的意义；相当于"有序 + 分布整形"一步到位。

driver 可以换
。描述里支持 gaussian / cauchy / uniform 等驱动分布。厚尾场景选 cauchy 往往比高斯更贴近真实；想保守就统一用 uniform——它其实就是把排名线性映射回去。

横截面版本
`quantile(x, driver, sigma)`
是同一个思路在截面上的应用，
`sigma`
控制输出尺度。

一个容易漏的点：这类变换对窗口 d 的敏感度很高——窗口短时排名噪声大，映射就抖动；使用前先跑一遍不同 d 的稳定性，别让窗口选择主导了结论。
- [code_template] `ts_quantile(x, d)`
- [code_template] `quantile(x, driver, sigma)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
