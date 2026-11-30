---
title: "【Alpha Idea】'3年EPS增长'的过度外推与定价纠偏 —— 一个欧洲市场盈利成长反转因子的诞生记"
type: forum_insight
permalink: memory/forum_insights/forum_43153154839831_-alpha-idea-3-eps
item_id: 43153154839831
votes: 0
tags: [forum, self_correlation]
---

# 【Alpha Idea】"3年EPS增长"的过度外推与定价纠偏 —— 一个欧洲市场盈利成长反转因子的诞生记

## Observations
- [summary] 首先感谢国区老师提供的这次交流机会，回想起当初在论坛读alpha灵感的时候仿佛就在昨天。本次研究最初触发点是行为金融三条经典文献与一个市场现象的交叉：

-
De Bondt & Thaler (1985)《Does the Stock Market Overreact?》
：极端历史表现分组后出现收益反转——市场对信息"反应过头"；
-
Lakonishok, Shleifer & Vishny (1994)《Contrarian Investment, Extrapolation and Risk》
：投资者系统性线性外推公司历史增长，导致"成长溢价"被过度定价；
-
La Porta et al. (1997)《Good News for Value Stocks》
：成长股常收获"坏消息"、价值股常收获"好消息"——高增长预期兑现的概率系统性偏低。

市场现象观察：欧洲市场机构投资者对"长期盈利高增长"股票的追捧非常明显（财报季"growth champion"叙事），而这类公司在随后 1-2 年往往出现增速收敛（盈利增长的均
值回归，Fama & French 直觉），为反转策略提供窗口。

投资者最容易外推的显性指标，就是"过去 N 年 EPS 增长了多少"。外推偏差越大、纠偏空间越大。3年窗口既长到能区分真实成长性，又短到能捕捉过度外推；而盈利数据天然滞后，给了定价纠偏一个"慢变量"可供获取。

一句话：
做空子行业内 3 年盈利增速最高的"明星股"，做多被悲观情绪打压的低增速股
，赚"盈利增长均值回归 + 估值修复"双重的钱。

在数据方面我选择了  fundamental31数据集中的 fnd31_pctchg3yeps 字段（平台给出的描述是：3-yr Growth in TTM Earnings per Share. It is defined as the percent change in a stock's most recent trailing 12-month earnings per share (EPS) as compared to its EPS 12 quarters ago. 过去12个月每股收益（TTM EPS）的3年增长率。该指标定义为一只股票最近12个月每股收益（EPS）与其12个季度前EPS的百分比变化。），该字段目前仅有1个alpha已提交，属于
冷门字段，天然低相关性

在数据准备方面

1. 数据回填：盈利数据按季度披露、且有滞后。用 ts_backfill(x, 20) 向前填充 20 天，保证因子在稀疏披露期间仍有连续覆盖；
2. 去噪（稳健聚合）：ts_median(x, 20) 取 20 天窗口中位数而非均值——财报发布瞬间的巨额一次性项目（重组、减值、非经常收益）会剧烈扰动均值，中位数则只保留持续性盈利成长信号；
3. 截面标准化：group_zscore(x, subindustry) 在细分子行业内标准化——消除行业间成长性差异（如科技 vs 公用），得到"行业内相对增速"这一可比信号。

这里有一个关键决策：只用 1 个数据字段以及 1 个 group 字段），保持"干净"——单数据集 ATOM 结构可跳过 IS Ladder 阶梯测试，降低过拟合面。

最终实现因子的方向与触发：
负号做空高增长
；trade_when(delta>0) 仅增速改善日更新仓位。以下是因子表达式：

trade_when(ts_delta(ts_backfill(fnd31_pctchg3yeps, 5), 5) > 0, -group_zscore(ts_median(ts_backfill(fnd31_pctchg3yeps, 20), 20), subindustry), -1)
- [code_template] `ts_backfill(x, 20)`
- [code_template] `ts_median(x, 20)`
- [code_template] `group_zscore(x, subindustry)`
- [code_template] `trade_when(delta>0)`
- [code_template] `trade_when(ts_delta(ts_backfill(fnd31_pctchg3yeps, 5), 5) > 0, -group_zscore(ts_median(ts_backfill(fnd31_pctchg3yeps, 20), 20), subindustry), -1)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[SELF_CORRELATION]]
