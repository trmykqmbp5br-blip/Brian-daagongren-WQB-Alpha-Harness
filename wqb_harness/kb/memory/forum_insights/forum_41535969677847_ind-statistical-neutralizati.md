---
title: "IND区域 + Statistical Neutralization 实战初探：从apacm6市值反转因子说起"
type: forum_insight
permalink: memory/forum_insights/forum_41535969677847_ind-statistical-neutralizati
item_id: 41535969677847
votes: 0
tags: [forum, low_fitness, low_sharpe, low_2y_sharpe, concentrated_weight]
---

# IND区域 + Statistical Neutralization 实战初探：从apacm6市值反转因子说起

## Observations
- [summary] 6月18日平台把
Statistical Neutralization
开放给了IND（详见平台公告），这是一个重要的更新。分享一下我在IND区域用apacm6_total_market_cap_usd做的一些实测，供大家参考。

测试设计

数据集：apacm6_total_market_cap_usd（总市值），IND区域，TOP500宇宙

设置：Statistical Risk Neutralization（STATISTICAL），Decay=30，Truncation=0.08

核心表达式（5个操作符）：

`-ts_zscore(ts_returns(winsorize(ts_backfill(apacm6_total_market_cap_usd, 120), std=4), 252), 3)`

含义：总市值过去252天的表现 → 近3天z-score → 取负端（市值近期相对跌幅大的股票）

不同group_neutralize维度对比

额外中性化

Fitness

IS Sharpe

Robust Sharpe

2Y Sharpe

操作符

无（仅STATISTICAL）

1.20

2.29

1.39

3.27

5

Market

1.26

2.35

1.46

3.19

7

Sector

1.25

2.34

1.50

3.08

7

Country

1.26

2.35

1.46

3.19

7

Industry

1.55

2.71

1.59

3.32

7

几个发现

1.
Industry组内中性化效果最突出
：同样是加一层group_neutralize，industry组别在中性化效果上明显优于market/sector/country。注意这里的group_neutralize(industry)是在STATISTICAL风险模型中性化的基础上叠加的行业分类中性化，两者是互补关系。

2.
2Y Sharpe全部远超门槛
（≥1.58）：即使无group中性化也有3.27，说明这个信号在IND区域时序上很稳健。

3.
操作符代价
：加一层group_neutralize从5op升到7op（超出≤6的建议）。7个op在Genius排名会扣分，提交前需要权衡。

后续方向

目前Fitness 1.55离提交还有差距。下一步准备：

加条件逻辑（trade_when + ts_corr）进入改进阶梯Stage 2

调decay和truncation做精调

尝试不同数据集的组合信号

IND区域总体参与者相对少，从个人经验看prod correlation压力可能比USA小。欢迎交流讨论！
- [code_template] `ts_zscore(ts_returns(winsorize(ts_backfill(apacm6_total_market_cap_usd, 120), std=4), 252), 3)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[LOW_FITNESS]]
