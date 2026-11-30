---
title: "【Alpha灵感】Brain Tips 新闻数据的 Alpha 优化"
type: forum_insight
permalink: memory/forum_insights/forum_21781672860567_-alpha-brain-tips-alpha
item_id: 21781672860567
votes: 0
tags: [forum, high_turnover]
---

# 【Alpha灵感】Brain Tips 新闻数据的 Alpha 优化

## Observations
- [summary] Post: Working on news datasets

Link:
https://support.worldquantbrain.com/hc/en-us/community/posts/8918440691223--BRAIN-TIPS-Working-on-news-datasets

处理新闻数据集时的一个简单想法可能如下：

事件检测：对于特定股票，确定与该股票相关的新闻发生的日期（您可以通过检查 NaN 和非 NaN 值来做到这一点）。

作业：一旦识别出新闻信息中的相关事件，该股票的仓位就可以视为该新闻对股票价格百分比变化的影响。

持仓：在剩余的时间内，您可以简单地持有您分配的仓位。

按照上述步骤，alpha 可能是： trade_when(news_tot_ticks, news_pct_5_min,-1)

改进范围：在这种情况下，可以在所有三个级别上进行改进。

事件检测也可以通过各种其他方式完成，不同的检测方法可以显着改变您的 alpha 表达。 您可以通过查看“学习”部分中的新闻数据字段来想到其他一些分配方式。 此外，您可以通过设置阈值或衰减 Alpha 来提高 Alpha 性能，而不是仅仅保留 Alpha。 欢迎所有见解或改进！

优化流程

我开始使用Brain Tips给出的alpha模拟，但结果并不好. 可以看出，尽管是建立在top3000之上，但换手率和回撤率都很高，覆盖率也很低

阅读文档后，我意识到有一个非常好的新闻 alpha 想法可以应用：
假设 ：
我们研究了上个季度大幅重新定价的股票。 如果近期股价下跌超过10%，下跌趋势可能会持续，因此可以做空。 另一方面，如果自重新定价以来该季度已过去相当长的时间，则应持有多头头寸，因为在过去持续的抛售压力之后，该股可能会开始上涨。
执行 ：
我们使用 ts_arg_min 运算符找到收益下降 10% 的最低持续时间的最近一天。

我发现数据新闻集通常适用于 ts_arg_min 或 ts_arg_max 等运算符。 我还继续暗示通过使用 arc_tan 来提高 alpha 以使值更接近。 另外，我会延长alpha申请时间，5分钟对于投资者在消息出现时决定建仓的时间太短了。

信号已经大大增强，可以发送alpha了。 然而，存在一个问题：多空不平衡。 我尝试使用 alpha 等级，但信号丢失了。 请问各位老师、朋友有什么办法可以改善这种情况吗？ 谢谢。
- [code_template] `trade_when(news_tot_ticks, news_pct_5_min,-1)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
