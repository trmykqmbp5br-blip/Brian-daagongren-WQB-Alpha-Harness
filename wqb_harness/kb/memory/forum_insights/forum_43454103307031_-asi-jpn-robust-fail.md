---
title: "【ASI 实测复盘】JPN / Robust 子市场 FAIL 的系统性排查：40+ 条仿真，含一份「无效方向」清单"
type: forum_insight
permalink: memory/forum_insights/forum_43454103307031_-asi-jpn-robust-fail
item_id: 43454103307031
votes: 0
tags: [forum, high_turnover, low_fitness, low_sharpe, low_robust_universe_sharpe, concentrated_weight]
---

# 【ASI 实测复盘】JPN / Robust 子市场 FAIL 的系统性排查：40+ 条仿真，含一份「无效方向」清单

## Observations
- [summary] 写在前面

这篇帖子记录我在
ASI 区域
冲击金字塔时，被
`LOW_ASI_JPN_SHARPE`
和
`LOW_ROBUST_UNIVERSE_*`
反复拦截的过程。前前后后跑了
40+ 条仿真
，把能想到的方向基本试了一遍，有成功也有大量失败。

之所以想写成帖子，是因为我在论坛里翻了一圈，发现
专门讲 ASI 子市场 FAIL 的实测记录很少
，大部分帖子在讲通用方法论，或者像那位前辈一样点到为止。所以我把全部原始数据和结论贴出来，尤其是
哪些方向完全无效
——这部分往往比"什么有效"更省仿真额度。

所有数据均为我自己在平台上的真实回测结果（E1），可直接复现。

一、问题描述

ASI 区域提交时会出现几个
其他区域没有
的额外检查项，其中最缠人的是这三个：

`LOW_ASI_JPN_SHARPE ← 日本子市场 Sharpe 不足
LOW_ROBUST_UNIVERSE_SHARPE.WITH_RATIO ← Robust 宇宙 Sharpe 不足
LOW_ROBUST_UNIVERSE_RETURNS ← Robust 宇宙收益不足`

它们最大的特点是：
和主 Sharpe 完全不联动
。我把主 Sharpe 从 1.96 一路提到 2.21，这三个 FAIL 一个都没自动消失。所以靠"继续加强信号"是死路，必须搞清楚它们各自的开关在哪。

二、实验设置

统一配置（ASI 区域，MINVOL1M 宇宙）：

region =
ASI
，universe =
MINVOL1M
，delay =
1

decay =
5
，neutralization =
STATISTICAL
，truncation =
0.02

pasteurization = ON，nanHandling = ON

基准信号结构（两腿价差 + 分组排名）：

`group_rank(
(ts_zscore(eps_y2_consensus_value, W)
- ts_zscore(mdl219_1_bpemtt, W)),
densify(sector)
)`

`eps_y2_consensus_value`
：一致预期 EPS（Analyst 类）

`mdl219_1_bpemtt`
：Model 类

三、结论一：窗口是 JPN FAIL 的开关（最重要发现）

我固定其他所有条件，只改
`ts_zscore`
的窗口 W，跑了一整轮：

窗口 W

Sharpe

Fitness

Turnover

FAIL 数

JPN FAIL

10

1.89

0.68

0.2402

3

❌ 有

20

1.96

0.84

0.1735

3

❌ 有

40

2.07

1.04

0.1297
- [code_template] `ts_zscore(eps_y2_consensus_value, W)`
- [code_template] `ts_zscore(mdl219_1_bpemtt, W))`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
