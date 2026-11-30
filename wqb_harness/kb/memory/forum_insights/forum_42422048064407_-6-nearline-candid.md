---
title: "近线到可交：6种精确调整策略测评（nearline→candidate）"
type: forum_insight
permalink: memory/forum_insights/forum_42422048064407_-6-nearline-candid
item_id: 42422048064407
votes: 0
tags: [forum, general]
---

# 近线到可交：6种精确调整策略测评（nearline→candidate）

## Observations
- [summary] 最近连续几批 Alpha 回测后出现大量 nearline（S 1.5x~1.58 / F 0.8~0.95，差一口气就能交），于是停下来做了一次系统性对比实验。核心思路：与其盲目换字段重做，不如在已有表达式上做精确增量调整。

实验设定

取一个基础表达式作为 baseline：

`a = ts_delay(x, d);
rank(group_zscore(a, industry))`

GLB / D1 / TOP3000 / SUBINDUSTRY 中性化，baseline：S≈1.48, F≈0.87, TO≈0.35。

依次测试 6 种微调策略。每种只做一层调整，观察对 S / F / TO / PC 的边际效果。

策略一：信号放大

方法：
对 zscore 后的信号乘以标量放大系数

`multiply(rank(group_zscore(a, industry)), m) # m ∈ {1.2, 1.5, 2.0}`

结果：

m=1.2：S +0.04，F +0.03，TO 几乎不变

m=1.5：S +0.07，F +0.05，TO +0.02

m=2.0：S +0.05，F 基本持平，TO +0.08（过度放大反而退化）

选 m=1.2~1.5，差 0.05 以内适用。m≥2 边际为负。

策略二：延长窗口

方法：
增加 ts_delay 或数据聚合窗口

`a = ts_delay(x, d2) # d2 ∈ {d+2, d+5, d+10}`

结果：

d+2：S 波动 ±0.02，无明确方向

d+5：S +0.03~0.06，约 60% 用例有正面效果

d+10：效果分化严重，TO 普遍上升

不稳定，高度依赖字段特性，不作为通用微调手段。

策略三：中性化扩粗

方法：
SUBINDUSTRY → INDUSTRY → MARKET 切换

`rank(group_zscore(a, g)) # g 从 SUBINDUSTRY 切换到 INDUSTRY`

结果（SUBINDUSTRY → INDUSTRY）：

S 变化 ±0.03~0.08，方向不确定

PC 通常下降 0.03~0.08

TO 通常下降 0.03~0.06

如果 PC 是瓶颈，优先用这招。SECTOR 太粗，可能吃掉太多有效信号。

策略四：截面标准化切换

方法：
rank + zscore 的组合顺序比你想的更关键。baseline 是 rank(group_zscore(...))，对比测试：

`group_zscore(a, industry) # 纯 zscore
rank(a) # 纯 rank
group_zscore(rank(a), industry) # 先 rank 再 zscore`

结果：

纯 zscore：S +0.06~0.12，TO 也涨 +0.06~0.10。S/F 差很多时用

纯 rank：S 可能微降，TO 最低，最稳

先 rank 再 zscore：S +0.03~0.05，TO 基本不变。
nearline 场景性价比最高，首推。

策略五：截断 & winsorize
- [code_template] `ts_delay(x, d)`
- [code_template] `rank(group_zscore(a, industry))`
- [code_template] `rank(group_zscore(a, industry)), m)`
- [code_template] `ts_delay(x, d2)`
- [code_template] `rank(group_zscore(a, g))`
- [code_template] `rank(group_zscore(...))`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
