---
title: "rank / zscore / group_rank 别乱用：中性化前这一步，决定你 OS 稳不稳"
type: forum_insight
permalink: memory/forum_insights/forum_42029118285847_rank-zscore-group_rank
item_id: 42029118285847
votes: 0
tags: [forum, general]
---

# rank / zscore / group_rank 别乱用：中性化前这一步，决定你 OS 稳不稳

## Observations
- [summary] 看论坛里不少人卡 VF、卡 OS，回头一看问题常常出在最不起眼的一步——信号进中性化前的
标准化选型
。rank、zscore、group_rank 看着都是"排序/标准化"，混用后果差很多。

坑一：rank 是序数、zscore 是距离，对离群敏感度相反。
rank 把极端值压到首尾、不敏感；zscore 用标准差度量、对极端值极敏感。同一个 momentum 信号，USA/TOP3000/D1 上 rank 版 self_corr 约 0.05、zscore 版约 0.12——zscore 把极端动量股拉太开，残存行业暴露，OS 一刷新就露馅。想稳用 rank，想抓尾部用 zscore 但要配 winsorize。

坑二：group_rank(sector) 和 group_neutralize(industry) 不是一回事。
前者只在行业内排序、
保留行业间差异
（行业 alpha 留住）；后者把行业均值减掉、
消除行业暴露
。想控行业暴露用 neutralize，想保留行业 alpha 用 group_rank。我有个 alpha IND/TOP3000/D1 用 group_rank(sector) 行业暴露 0.3，换 group_neutralize(industry) 直接降到 0.1。

坑三：直接拿原始分当权重 = size/liquidity beta。
raw price 或 raw fundamental 值排名，大票天然占优，信号退化成市值暴露。进信号前先 group_rank 或 zscore，别裸用。

选型没有银弹，但"先想清楚这一步要消什么暴露"比闭眼 rank 重要。祝大家 vf 早日 1.0（笑
- [code_template] `group_rank(sector) 和 group_neutralize(industry)`
- [code_template] `group_rank(sector) 行业暴露 0.3，换 group_neutralize(industry)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
