---
title: "【Community Leader -因子构造 💎 】MCP七十二变模板之news-sentiment点塔"
type: forum_insight
permalink: memory/forum_insights/forum_37140180319127_-community-leader---mcp
item_id: 37140180319127
votes: 0
tags: [forum, self_correlation]
---

# 【Community Leader -因子构造 💎 】MCP七十二变模板之news-sentiment点塔

## Observations
- [summary] `group_zscore(-ts_corr(<news/>, <sentiment/>, <days>), <group/>)`

最近由于没有什么好的思路，于是决定使用MCP工具来进行辅助，在七十二变中找到了一个不错的模板。这个模板捕捉
新闻交易活跃度
与
市场情感
之间的动态关系，能够有效寻找到相关数据集的信号，且在研究型的论文中也经常提及新闻与情绪间的相关性。

行为金融学的应用表现如下：

注意力驱动交易
：成交量反映市场注意力，情感反映市场情绪

信息扩散理论
：情感变化领先于交易行为变化

反应过度与反应不足
：捕捉市场对信息的非理性反应

MCP的解释中也给出了过拟合情况较低的优点，基于此思路也能替换不同数据集进行探索。

回测结果如下：

如果大家有更好的能够替换的数据集，欢迎来讨论！
- [code_template] `group_zscore(-ts_corr(<news/>, <sentiment/>, <days>), <group/>)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[SELF_CORRELATION]]
