---
title: "【Summer Experience Program at Shenzhen】shared from SD72354"
type: forum_insight
permalink: memory/forum_insights/forum_25012796882327_-summer-experience-program-at-sh
item_id: 25012796882327
votes: 0
tags: [forum, general]
---

# 【Summer Experience Program at Shenzhen】shared from SD72354

## Observations
- [summary] Experience & Feelings

首先感谢WorldQuant Brain Mainland China offer的这次机会，第一次参加线下的活动感觉很新奇，见到了一直在线上给我们上课的Mr Kai Huang & Mr Weijie Li，也很开心能和其他7名非常优秀的同学一起合作讨论。其次呼吁且欢迎后续想参加短训营的朋友们积极争取，在这个短训营里你可以收获理论和实践的双重丰富。

Difficulties

深圳短训营主要介绍了如何实现采用api进行alpha的挖掘和优化，当然也包括对idea的搜寻、对论文的研读和理解、手把手搭建代码框架、研究数据字段和运算符的优化和改进方向等等。在这个过程中我遇到过大大小小的问题，譬如搭建框架时抓取不到网页端的结果、好不容易找到一个有趋势的alpha可能又因为performance或者prod correlation而受阻。因为目前新顾问们都刚刚开始MAPC竞赛，如何提升alpha性能以及规避过高prod correlation都是需要考量的。

Alpha Example Sharing

`regression_neut(regression_neut(group_neutralize(group_zscore(ts_backfill(mdl77_5shortsentimentfactor_conc_ratio, 60), sector), bucket(rank(cap),range="0.1,1,0.1")), group_neutralize(group_zscore(cap,sector), bucket(rank(cap), range="0.1,1,0.1"))), ts_ir(returns-group_median(returns,sector),126))`
- [code_template] `group_neutralize(group_zscore(ts_backfill(mdl77_5shortsentimentfactor_conc_ratio, 60), sector), bucket(rank(cap),range="0.1,1,0.1"))`
- [code_template] `group_neutralize(group_zscore(cap,sector), bucket(rank(cap), range="0.1,1,0.1"))), ts_ir(returns-group_median(returns,sector),126))`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
