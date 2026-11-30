---
title: "【Alpha Idea】变便宜打败便宜——GBR 基本面比率 Δ-因子族的解剖、消融与模板化"
type: forum_insight
permalink: memory/forum_insights/forum_44089095804439_-alpha-idea-gbr
item_id: 44089095804439
votes: 0
tags: [forum, low_sharpe]
---

# 【Alpha Idea】变便宜打败便宜——GBR 基本面比率 Δ-因子族的解剖、消融与模板化

## Observations
- [summary] 在 GBR 这样"结构性便宜"的市场里，估值的水平几乎不产生 alpha。
但把同一个比率"位移化"、再用它自己的历史分位去标准化，结果完全不同。
下面是这个 idea 的完整解剖：为什么可能有效、哪一层在真正出力、哪里被证伪、怎么复用到别的数据上。

核心结论（TL;DR）

在 GBR/D1/TOP700、行业中性化之后，静态估值几乎不产生 alpha（
`rank(EBITDA/EV)`
Sharpe 仅
0.53
）；但把这个比率
位移化
（均值锚 Δ）再用
自身历史分位
标准化，Sharpe 跳到
2.71
。位移与自历史分位
单独使用都近乎无效
（0.71 / 0.95），只有耦合才超线性叠加（1+1≈4）。同时给出这个结论的完整边界：一个
预注册的安慰剂检验被部分证伪
（纯价格位移也能得 1.89），以及 28 组真实回测构成的消融矩阵。

alpha 骨架长这样（F = 基本面分子，D = 分母，N/M = 时间窗口）：

`rank( ts_quantile( ts_av_diff( divide(F, D), N), M, driver=gaussian ) )`

下面把它彻底拆开：
为什么可能有效、哪一层在出力、什么时候会失效、怎么复用到别的数据上。

目录

一｜核心 Idea：从"贵贱"到"重估速度"

二｜数据处理：一条四层流水线，每层都用回测验证

三｜实现方式与回测结果

四｜潜在可抽象的模板（T1 / T2）

五｜改进迭代与思考（踩坑、证伪回检、未解问题）

一｜核心 Idea：从"贵贱"到"重估速度"

1.1 灵感来源

市场现象（起点）：
GBR/TOP700 是典型的价值市场——指数被能源、银行、矿业、公用事业主导，脱欧后长期整体折价。"便宜"在这里很大程度上是
市场结构
而不是错误定价。实证印证：行业中性化后，水平因子
`rank(EBITDA/EV)`
- [code_template] `rank(EBITDA/EV)`
- [code_template] `rank( ts_quantile( ts_av_diff( divide(F, D), N), M, driver=gaussian ) )`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[LOW_SHARPE]]
