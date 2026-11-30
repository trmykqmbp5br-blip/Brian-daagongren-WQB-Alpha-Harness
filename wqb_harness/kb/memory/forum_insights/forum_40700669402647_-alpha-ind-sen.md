---
title: "【Alpha 总结】近期深耕 IND 区域，分享几个关于 Sentiment 的挖掘思路"
type: forum_insight
permalink: memory/forum_insights/forum_40700669402647_-alpha-ind-sen
item_id: 40700669402647
votes: 0
tags: [forum, high_turnover]
---

# 【Alpha 总结】近期深耕 IND 区域，分享几个关于 Sentiment 的挖掘思路

## Observations
- [summary] hello，大家好！最近我的研究重心稍微往 IND（印度）区域偏移了一些。大家都知道 IND 的波动性其实很大，非常适合挖掘一些中高频率的信号。 最近跑出了几个表现还不错的 Alpha（比如 ID 为 VkOqkrZJ 和 O0oq0LR1 的几个），主要集中在 Sentiment（情绪） 和 Model 类别。 简单复盘一下这波 IND 的思路： 1. 关注数据交叉： IND 的一些基础财务数据和舆情数据的结合，往往能产生奇效。比如我尝试了 vec_avg(primary_sentiment_score_transfer) 配合一些风险指标做中性化，效果着实令人惊叹！ 2. 参数微调： 对于 IND 这种高波动市场，decay 的设置很关键。我最近尝试了把 decay 稍微拉长（比如 120-220 之间），发现 PnL 曲线会平滑很多。 3. 指标筛选： 依然坚持我的老原则：turnover < 10%（虽然现在我会稍微放宽到 5% 以上以防过拟合），且 return 要能覆盖住换手成本。 目前 IND 的 Pyramid 还有很多空位，大家如果 USA 卷不动了，真的可以来 IND 试试看，这里的矿还是挺多的哈！
- [code_template] `vec_avg(primary_sentiment_score_transfer)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
