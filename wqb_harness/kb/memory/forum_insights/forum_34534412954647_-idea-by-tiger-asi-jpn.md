---
title: "【IDEA BY TIGER】关于在ASI，如何提升JPN表现不佳的一个思路"
type: forum_insight
permalink: memory/forum_insights/forum_34534412954647_-idea-by-tiger-asi-jpn
item_id: 34534412954647
votes: 0
tags: [forum, general]
---

# 【IDEA BY TIGER】关于在ASI，如何提升JPN表现不佳的一个思路

## Observations
- [summary] 一、首先我们来看一下初始的signal及其在country维度下的pnl表现（应大群要求，这里隐去了df，因为这个不重要），我们可以看到这个初始的signal的sharp为1.35，且在JPN其表现是负的

二、思路：既然只有JPN表现为负，那我们是不是可以去掉它，我想到的办法是将所有公司的市值先在country里分组，也就是group_mean(cap,1,country)；再对其进行排名，也就是rank(group_mean(cap,1,country))；这个时候我们需要知道JPN在所有国家排名的中的位置，通过提问大模型，我们知道日本排在第四，如图：

三、既然JPN排名第四，那么其在rank(group_mean(cap,1,country))的位置可能是在0.6-0.8之间；那么我们通过如下表达式，可以达到去除jpn的效果：

signal=s_log_1p(winsorize(ts_backfill(vec_choose(df,nth=0),22),std=4));

gr = rank(group_mean(cap,1,country));

if_else(or(gr>0.8,gr<0.6),signal,nan)

优化后的表现如下，就差一点点了：

四、再对其二阶，done
- [code_template] `group_mean(cap,1,country))`
- [code_template] `winsorize(ts_backfill(vec_choose(df,nth=0),22),std=4))`
- [code_template] `rank(group_mean(cap,1,country))`
- [code_template] `if_else(or(gr>0.8,gr<0.6),signal,nan)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
