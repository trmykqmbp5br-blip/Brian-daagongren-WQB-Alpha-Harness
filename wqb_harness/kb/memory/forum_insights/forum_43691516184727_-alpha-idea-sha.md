---
title: "【Alpha Idea】财报财季日历：从一张筛选表里的负 Sharpe，到一条 20bp Margin 的 GLB alpha"
type: forum_insight
permalink: memory/forum_insights/forum_43691516184727_-alpha-idea-sha
item_id: 43691516184727
votes: 0
tags: [forum, high_turnover, low_fitness, low_sharpe, self_correlation, low_margin]
---

# 【Alpha Idea】财报财季日历：从一张筛选表里的负 Sharpe，到一条 20bp Margin 的 GLB alpha

## Observations
- [summary] 一、核心 Idea

1.1 灵感来源：一张 500 条筛选表里，排第一的是个负号

事情从 GLB 区 EARNINGS 主题开始。这个主题下有 5 个数据集、44 个字段：财报日历（ern3_*）、财报事件事实（ern6_*/cube_*/is_*_fiscal_quarter）、财报日期变动（ern5_*）、北美财报日历（earnings_date_*）、以及电话会情绪矩阵（*_sentiment_*）。我先按"字段 × 模板"的组合跑了一轮批量回测——500 条，2 槽 × 10 每条批，筛选口径是 |Sharpe|>1 且 |Fitness|>0.5（初筛不看 PC/PPAC）。446 条跑完，13 条合格。

有意思的是排序。按 |Sharpe| 降序，前六名全是**负** Sharpe，而且表达式长得几乎一模一样：

| 序号 | alphaID | Sharpe | Fitness | Margin | Turnover | 表达式（中性化均为 STATISTICAL） |
|---|---|---|---|---|---|---|
| 1 | `GrbkxrpQ` | **-1.53** | -0.56 | -2.72bp | 28.57% | `group_zscore(ts_zscore(vec_avg(next_earnings_quarter_cube), 66), industry)` |
| 2 | `ZYbrmxP8` | -1.46 | -0.52 | -2.58bp | 28.59% | 同上，字段换 `fiscal_quarter_cube` |
| 3 | `vRrdo58Q` | -1.42 | -0.53 | -2.82bp | 23.54% | 同上，字段换 `cube_next_earnings_quarter` |
| 4 | `1YXJAmXz` | -1.40 | -0.53 | -2.89bp | 22.51% | 同上，字段换 `next_earnings_quarter` |
| 5 | `mLmZozA5` | -1.38 | -0.53 | -2.93bp | 23.62% | 同上，字段换 `fiscal_reporting_quarter` |
| 6 | `qMxgGdVj` | -1.37 | -0.52 | -2.91bp | 23.63% | 同上，字段换 `next_earnings_quarter_2` |

六个**不同数据集、不同字段**，落到同一副骨架、同一量级的负 Sharpe、同一量级的负 Margin。这不像巧合，更像一个稳定的反向信号。所以第一步不是"优化"，是**先把符号翻过来**：

```
-group_zscore(ts_zscore(vec_avg(next_earnings_quarter_cube), 66), industry)
```

翻完 S≈+1.53。整个过程里，这一步是唯一"免费"的收益。

1.2 为什么这个逻辑可能带来超额收益

**假设一：财报"财季号"是一个被市场逐步定价的阶梯状态量。** `next_earnings_quarter_cube` 是"下次财报所属的财季号（1-4）"。它一年里从 1→2→3→4→1 跳四次，每次跳变都对应一次真实财报的落地。市场对"下一次财报窗口"的风险定价是渐进的：越接近下次财报，不确定性溢价越高；越远离上次财报，公告后漂移的信息被消化得越彻底。这个字段本身不描述"好坏"，它描述的是**"公司处在财报周期的哪个位置"**——而周期位置恰恰是横截面上可比较、可持续的状态变量。

**假设二：信号藏在"跳变幅度"里，而不是"时间距离"里。** 这是本案例最反直觉的一点。`ts_zscore(·, 66)` 的分母是过去 66 天的标准差。财季号在一段时间内不变时，这个阶梯是平的；一旦跳变，分母被"跳变的落差"撑起来。而 **4→1 的跨年切换落差是 1→2 的三倍**——也就是说，这个算子实际上在区分"刚刚跨过财年边界的公司"和"只是在季度内滚动的公司"。前者被赋予更极端的标准化取值。如果市场上存在对财年切换（年报披露、审计定调、指引重置）的定价不足或定价过度，这个机制就能转化为收益。

**假设三：方向必须由数据定，不能由故事定。** "财季号是 3"不构成任何买卖理由——它没有方向先验。这既是它可能是反向信号的原因，也是它的优势：一个没有方向先验的字段，一旦回测给
- [code_template] `group_zscore(ts_zscore(vec_avg(next_earnings_quarter_cube), 66), industry)`
- [code_template] `ts_zscore(·, 66)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
