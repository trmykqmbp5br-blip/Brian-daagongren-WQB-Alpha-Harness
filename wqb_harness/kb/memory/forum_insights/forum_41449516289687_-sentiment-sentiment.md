---
title: "【sentiment模板】帮助点sentiment塔"
type: forum_insight
permalink: memory/forum_insights/forum_41449516289687_-sentiment-sentiment
item_id: 41449516289687
votes: 0
tags: [forum, general]
---

# 【sentiment模板】帮助点sentiment塔

## Observations
- [summary] 模板：

`group_neutralize(reverse(ts_max(【snt21_pos】 - 【snt21_neg】, 【days】)), 【group】)`

以下是AI 解释：

### 核心内容摘要：

1. 经济学假说（Sentiment Volatility & Reversal Effect）：
•  snt21_POS  和  snt21_NEG 别是新闻中正负面情感分数的标准差（波动率），用以衡量市场舆论的分歧度。
•  snt21_POS - snt21_NEG
代表正面新闻分歧度相对于负面新闻分歧度的净值。当该值升高时，意味着正面消息的观点极度不一致（部分极度乐观，部分中立/观望），通常是散户投机炒作或争议性利好的体现。
•  ts_max(..., 5)  捕捉过去 5 个交易日（1 周）内该分歧度的峰值内
•  reverse(...)
1）执行反转/逆向策略：由于近期过度炒作（正面分歧度大）的股票容易在短期内被高估，本策略倾向于做空近期正面情绪分歧达到峰值的股票，做多舆论稳定的股票。

2. 行业中性化（ group_neutralize ）的作用：用消除不同细分行业（Subindustry）天然的舆论属性差异（例如科技股的舆论波动天然大于公用事业股）。通过中性化，仅在同行业内部寻找相对最被过度炒作的股票进行做空。
- [code_template] `group_neutralize(reverse(ts_max(【snt21_pos】 - 【snt21_neg】, 【days】)), 【group】)`
- [code_template] `ts_max(..., 5)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
