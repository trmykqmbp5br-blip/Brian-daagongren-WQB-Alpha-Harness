---
title: "【Summer Experience Program at Shenzhen】经验来自TL87739"
type: forum_insight
permalink: memory/forum_insights/forum_25011325553943_-summer-experience-program-at-sh
item_id: 25011325553943
votes: 0
tags: [forum, general]
---

# 【Summer Experience Program at Shenzhen】经验来自TL87739

## Observations
- [summary] 1. Experience:

这几天熟练了对
API
的使用，批量的跑出了很多
alpha
。同时在复现论文，以及将一个弱
alpha
优化成强
alpha
的技术上面也有所收获。

2. Difficulty Encountered:

对于我而言最大的困难在第二天。当时被分配到复现论文然后做出
Price-Volume
的
alpha
。但是
pv
相关的论文很多都采用高频数据，或者在
GLB
范围内主信号做出来不尽人意。当时换了很多的论文都没做出一个可以继续增强的主信号。后来听了老师的方法对于高频数据进行降频，终于做出了一个可以增强的主信号，之后也成功迭代出不同的
alpha

3. Alpha Example Sharing:

`market_pv = group_mean(returns,1,country); modified = ts_backfill(mdl26_stmt_dffsn_fq1_rnngs_30,21); short_term_excess_return = ts_mean(returns-market_pv,5); long_term_excess_return = ts_mean(returns-market_pv,120); parf = regression_neut(regression_neut(modified,short_term_excess_return),long_term_excess_return); group_zscore(parf,densify(subindustry))`

可以泛化出模板迭代不同的
analyst
和
pvdatafield
，能做出很多
alpha

4. Send a Message:

短讯营是一个很好的了解
brain
平台做
alpha
的技巧，以及同学之间互相分享
alpha
灵感与模板的机会，希望大家也能积极参与

5. Share my Voice:

During the week at the camp, I acquired numerous techni
- [code_template] `group_mean(returns,1,country)`
- [code_template] `ts_backfill(mdl26_stmt_dffsn_fq1_rnngs_30,21)`
- [code_template] `ts_mean(returns-market_pv,5)`
- [code_template] `ts_mean(returns-market_pv,120)`
- [code_template] `group_zscore(parf,densify(subindustry))`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
