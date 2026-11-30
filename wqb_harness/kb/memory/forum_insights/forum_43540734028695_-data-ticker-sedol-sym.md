---
title: "【Data】怎么用 ticker、sedol、财报日这类 SYMBOL 字段"
type: forum_insight
permalink: memory/forum_insights/forum_43540734028695_-data-ticker-sedol-sym
item_id: 43540734028695
votes: 0
tags: [forum, general]
---

# 【Data】怎么用 ticker、sedol、财报日这类 SYMBOL 字段

## Observations
- [summary] Data Explorer 里按 type 筛，除了常见的 MATRIX、VECTOR、GROUP，还有一类叫 SYMBOL。USA TOP3000 / D1 现在能看到 8 个：pv1 里的 ticker、sedol、cusip、isin，以及 model30 里四个 period_end_*_date。EUR / ASI / KOR 上，model29、model33、model38 还有更多「看起来像日期、类型却是 SYMBOL」的字段。

这篇只验证一件事：SYMBOL 格子里不是大小，是身份。能做的是比较等不等于、抓它哪一天变了；不能做的是 rank、ts_mean、scale。下面分两路：证券代码，和预测模型里的财报日字符串。数字来自 2026-09-17 的 Data Explorer。

一、核心 Idea

MATRIX 是「这只票今天这个数有多大」。SYMBOL 是「这只票今天叫什么、被标在哪个财报期上」。代码本身没有多空方向；财报日字符串也没有。有方向的是变化：ticker / sedol 变了，往往是更名、换份额、映射跳了；period_end_fq1_date 变了，是卖方模型把「当前季」滚到下一季——分析师数字会在同一天换一套分母。

所以我只用三件事：

等不等于：x != ts_delay(x, 1)，当天变没变。

变了多久：days_from_last_change(x)，事件衰减窗。

变之前是什么：last_diff_value(x, d)，必要时对照旧身份。

GROUP 字段（sector、industry）是给人做组内横比的；SYMBOL 身份码几乎一人一码，拿去 group_rank 没有组内对手。官方 densify 是给分组字段压缩空桶的，不是把 ticker 变成行业。

二、数据处理

Data Explorer 先选好 region / delay / universe，再把 type 滤成 SYMBOL。官方 Data 文档把 MATRIX、VECTOR 写得很清楚，SYMBOL 没有单独成章，但字段列表本身已经能分成两堆。

Data Explorer 类型

格子里是什么

能不能直接当信号

MATRIX

每个交易日、每只票一个数

可以。rank / ts_delta / scale 都是为它准备的

VECTOR

每个交易日、每只票一串数

不行。要先用 vector 算子压成 MATRIX

GROUP

分组标签，比如 sector / industry

不行。给 group_rank、group_zscore 当第二参数

SYMBOL

字符串身份或日期码，不是大小关系

不要 rank。用来比「变没变」、抓事件

第一堆：pv1 身份码，覆盖完整

ticker、sedol、cusip、isin 都在 Price Volume Data for Equity（pv1），USA / GLB / ASI / EUR / CHN / KOR 都能看到，覆盖都是 1.0。CHN、KOR 上这四个字段的金字塔乘数是 1.4，比 USA 的 1.1 高。

字段

数据集

USA TOP3000 覆盖

USA 用户 / Alpha

GLB 用户 / Alpha
- [code_template] `ts_delay(x, 1)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
