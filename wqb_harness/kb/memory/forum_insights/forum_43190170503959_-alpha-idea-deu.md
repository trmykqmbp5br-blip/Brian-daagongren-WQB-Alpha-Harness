---
title: "【Alpha Idea】DEU 市场的“核心+卫星”组合：用年度表现互补的子信号，救活一条交不出去的分析师修正因子"
type: forum_insight
permalink: memory/forum_insights/forum_43190170503959_-alpha-idea-deu
item_id: 43190170503959
votes: 0
tags: [forum, high_turnover, low_fitness, low_sharpe, low_2y_sharpe, concentrated_weight]
---

# 【Alpha Idea】DEU 市场的“核心+卫星”组合：用年度表现互补的子信号，救活一条交不出去的分析师修正因子

## Observations
- [summary] 先交代背景，这篇不是从研报出发的灵感帖，是被逼出来的。8 月下旬我在 DEU（TOP500，delay 1）手里囤了四百多条单字段因子，一条都交不出去：字段在当期 Power Pool 主题目录里的，被 PURE_POWER_POOL_THEME 拒；目录外的，按 Regular 严档要过近两年 Sharpe 阶梯和 Fitness 1.0，全挂。最后是靠一个很朴素的想法，24 次回测、一轮大概 40 分钟，交上了一条 Sharpe 2.19 / Fitness 1.85 的组合，提交检查一次过。下面按活动要求的五个部分把过程写清楚。

一、核心 Idea：核心出长期收益，卫星专门补核心的坏年

起点是逐年 Sharpe 表。我把 DEU 存量里最强的几条单字段因子的 yearly stats 拉出来一排，发现一个很整齐的错位：

分析师长期盈利修正因子（analyst_revision_horizons 的 secondary_earnings_revision_component_long_term_5）全期 Sharpe 1.94、Fitness 1.65，是存量里最好的，但 2023 年只有 -0.08，近两年阶梯直接挂。

model230 那几个基本面估值/盈利趋势字段（fc_ebop、rel5yep、pfgmtt）全期只有 0.6 到 1.3，单独看根本不值一交，可 2022 到 2023 年恰好都在 1.5 以上。

这两类信号信息来源不一样，一个是卖方分析师的预期变化，一个是会计数据算出来的估值和盈利动量。分析师预期变化在多数年份能选出股票，但它有明显的“整体失灵年”（2020、2023 都是），而估值类信号在预期数据不管用的年份反而站出来了。我没去深究 2023 年欧洲分析师修正为什么失效，实证上就是失效了。既然两边在不同年份轮流有效、又都是横截面选股信号，把它们标准化以后等权相加，谁的年份谁扛，各自的噪音互相抵消，整体的年度稳定性应该比任何一条单独都好。这就是我说的核心加卫星：核心负责长期的 alpha，卫星不求全期多强，只求在核心的坏年顶上。

二、数据处理

用到两个数据集，三个字段：

analyst_revision_horizons，字段 secondary_earnings_revision_component_long_term_5，长期视角的次要盈利指标修正分量，做核心。

model230，字段 mdl230_allcap_sedol_fc_ebop（EBO 内在价值除以价格，一个前瞻估值分数）和 mdl230_allcap_sedol_rel5yep（滚动 EP 相对自身 60 个月均值的标准化偏离，一个盈利动量分数），做两个卫星。

处理上就三件事。第一，这几个字段更新频率低、覆盖不满，全部 ts_backfill 120 天，不然 TOP500 里一大半股票是空的。第二，winsorize 到 4 个标准差，model 类字段偶尔有极端值。第三，把中性化做在每个子信号里面而不是组合外面：核心用市值十分位分组做 group_neutralize，卫星用 group_rank 在 subindustry 里排名。为什么不在外面套，后面第五部分说。

三、实现方式

结构就是三个 zscore 相加，权重 1:1:1：

zscore( group_neutralize( winsorize( ts_backfill(核心字段, 120), std=4 ), bucket(rank(cap), range='0.1,1,0.1') ) )
+ zscore( group_rank( winsorize( ts_backfill(卫星1, 120), std=4 ), subindustry ) )
+ zscore( group_rank( ts_rank( ts_backfill(卫星2, 120), 126 ), subindustry ) )

设置：DEU / TOP500 / delay 1，decay 6，neutralization 用 FAST，truncation 0.08。decay 6 是因为这几个字段本身就慢，换手已经很低了，decay 主要是压一点点噪音；FAST 中性化是 DEU 这批单字段因子跑出来最稳的一档，直接沿用。

回测结果（2014 到 2023）：Sharpe 2.19，Fitne
- [code_template] `zscore( group_neutralize( winsorize( ts_backfill(核心字段, 120), std=4 ), bucket(rank(cap), range='0.1,1,0.1') ) )`
- [code_template] `zscore( group_rank( winsorize( ts_backfill(卫星1, 120), std=4 ), subindustry ) )`
- [code_template] `zscore( group_rank( ts_rank( ts_backfill(卫星2, 120), 126 ), subindustry ) )`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
