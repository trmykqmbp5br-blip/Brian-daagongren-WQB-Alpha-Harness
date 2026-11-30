---
title: "How to transform negatively correlated alphas ?"
type: forum_insight
permalink: memory/forum_insights/forum_22994798609303_how-to-transform-negatively-corr
item_id: 22994798609303
votes: 0
tags: [forum, general]
---

# How to transform negatively correlated alphas ?

## Observations
- [summary] 您好,我有一个关于这种负相关 alpha 的问题。

在中国市场,我有相当多这种完全负相关的alpha,但我不知道如何将它们转换回正相关。

我认为这种完全负向曲线意味着存在大量信号?

只是我们需要适当的转换?

例如,以这个alpha为例:

alpha=abs(ts_corr(rank(ts_delta(log(volume), 2)), rank(((close - open) / open)), 6));

我尝试过

reverse(alpha)
inverse(alpha)
1-rank(alpha)
-alpha
1-1/alpha
rank(1/alpha)

但都无法帮助我将其转换为完全正相关。

我希望有人能帮助我解决这个问题。
- [code_template] `ts_corr(rank(ts_delta(log(volume), 2)), rank(((close - open) / open)), 6))`
- [code_template] `rank(alpha)`
- [code_template] `rank(1/alpha)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
