---
title: "【Alpha Idea】财报电话会的'情绪概率差'——EUR 市场的事件情绪因子与'低相关性'设计"
type: forum_insight
permalink: memory/forum_insights/forum_43620895448343_-alpha-idea-eur
item_id: 43620895448343
votes: 0
tags: [forum, low_sharpe, self_correlation]
---

# 【Alpha Idea】财报电话会的"情绪概率差"——EUR 市场的事件情绪因子与"低相关性"设计

## Observations
- [summary] 一、核心 Idea

灵感来源
：财报电话会是管理层全年信息密度最高的"自白"，文本情绪数据也被用得很广。但我注意到大多数做法是把情绪压成一个 tone 分数——而新一代情绪数据给出的其实是
[正/中/负] 三类概率分布
。一个直觉问题是：

如果情绪是一条分布，那么"正面概率 − 负面概率"这个
分布层面的净情绪
，是不是比单一 tone 分数携带更多信息？尤其是它的
不确定性
（中性概率）信息？

为什么它可能有效
：财报电话会情绪的传导是非即时、非对称的——披露 → 分析师消化 → 资金跟随之间存在滞后，构成潜在漂移（PEAD 的情绪版本）。但同时，情绪
水平
在横截面上不可比：不同公司、行业、年份的"乐观"含义完全不同。

于是形成核心假设：

先把"净情绪"相对
自身长期历史
做标准化（把水平变成"意外"），再用
符号幂
放大两端极端值——做多"净情绪显著高于自身常态"的公司，做空反向者。

二、数据处理

项目

内容

Dataset

`earnings_sent_matrix`
（Global Earnings Call Sentiment Matrix）

关键字段

`positive_sentiment_probability_3`
、
`negative_sentiment_probability_3`
（三类分布中的正/负概率）

数据形态

MATRIX；EUR 横截面覆盖 ~50.6%，日期覆盖 100%；
事件驱动
，随电话会披露更新（非日频）

清洗 1

事件数据天然稀疏 → 用
`ts_backfill(d)`
做
有界前向填充
，保证时间序列连续（d 是"情绪有效期"参数，见第五节）

清洗 2

不做插值、不做跨股票池填充，避免引入前视

标准化

`ts_zscore(x, L)`
做
自身历史标准化
——这一步是"水平 → 意外"的翻译器

组合

`pos_z − neg_z`
得净情绪…即"情绪意外差"；再
`signed_power(·, e)`
放大尾部

一个数据探索结论
：同数据集的
`overall_sentiment_score`
（argmax 类别标签）单独使用 Sharpe 只有 ~1.2–1.5；而
保留概率差
的信息量明显更高。这提示：
当数据给出分布时，尽量用分布，而不是把它塌缩成标签。

三、实现方式

最终表达式
（Fast Expression 核心逻辑）：

`signed_power( subtract( ts_zscore(ts_backfill(positive_sentiment_probability_3, 60), 250), ts_zscore(ts_backfill(`
- [code_template] `ts_zscore(x, L)`
- [code_template] `signed_power(·, e)`
- [code_template] `signed_power( subtract( ts_zscore(ts_backfill(positive_sentiment_probability_3, 60), 250)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[LOW_SHARPE]]
