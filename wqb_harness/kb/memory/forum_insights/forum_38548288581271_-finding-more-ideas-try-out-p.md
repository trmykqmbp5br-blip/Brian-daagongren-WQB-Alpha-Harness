---
title: "🖊️ Finding more ideas: Try out popular indicators first"
type: forum_insight
permalink: memory/forum_insights/forum_38548288581271_-finding-more-ideas-try-out-p
item_id: 38548288581271
votes: 0
tags: [forum, general]
---

# 🖊️ Finding more ideas: Try out popular indicators first

## Observations
- [summary] Alpha ideas can be found through research papers, finance journals, technical indicator websites, and forums. Looking around, you will find many ideas awaiting you to explore.

You can start by implementing popular indicators. Some useful websites for finding indicators include:

Investopedia

StockCharts

Incredible Charts

If you encounter difficulties, don't stress out. Usually, initial idea implementation on BRAIN might not be as expected. You should try different combinations of operators and variables.

Here is an example of how an indicator can be used.

`STO=100*(close-low)/(high-low); alpha = if_else(STO<20,1,if_else(STO>80, -1, 0)); ts_decay_linear(ts_rank(alpha,60),20)`

The above alpha identifies stocks at extreme price levels (overbought/oversold) using the Stochastic Oscillator and Bets that prices will revert to the mean then uses ts_rank to normalize the signal historically and use ts_decay_linear to smooth the final output and reduce excessive trading

For more ideas and tips to implement, check out our
community

Happy research!
- [code_template] `if_else(STO<20,1,if_else(STO>80, -1, 0))`
- [code_template] `ts_decay_linear(ts_rank(alpha,60),20)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
