---
title: "新手如何解决Sub-universe Sharpe 太低不能提交问题"
type: forum_insight
permalink: memory/forum_insights/forum_36881009213207_-sub-universe-sharpe
item_id: 36881009213207
votes: 0
tags: [forum, low_sharpe, low_sub_universe_sharpe]
---

# 新手如何解决Sub-universe Sharpe 太低不能提交问题

## Observations
- [summary] 1.手搓alpha的过程

一开始都是根据老师给的模板直接批量跑，跑到能提交的，就直接提交，其实到提交了之后，我都不太清楚这alpha到底表达了什么意思。感觉很虚，所有就老老实实的跟着官网的教程走，今天分享的这个是第三章最后的一个题目，推荐用
operating_incomecap,ebitda,enterprise_value
四个字段来创建可以提交的alpha

一开始凭着感觉用ebitda/cap，也就是单位市值能产生多少的收益，然后group_backfill，group_rank，trade_when做一些数据填充和中性化操作，这样的指标去发现信号，但是用了多种方式都是没有Sharpe都很低，在1.16左右，捣鼓一两个小时弄不出来，就没有继续了，表达式和截图如下

a = group_backfill(group_rank(ebitda/cap,industry),subindustry,350);

trade_when(1,a,(ebitda/cap)<0.05)

在停止用ebitda/cap尝试之后，我做了一个决定，那就是让AI来帮我先梳理下这四个字段，然后按照信号强弱排个序，最后它给我推荐了operating_income/cap，这个表达式，果然它推荐的这个信号明显交强，而且是一个good评级，就是sub-universe太低过不了

a = group_backfill(group_rank(operating_income/cap,industry),subindustry,350);

trade_when(1,a,(operating_income/cap)<0.05)

2.问题原因以及解决的问题

对于这样的alpha我是不原因放弃的，今天必须硬刚它，于是操作如下图，就来到了一个关于如何提高sub-universe的帖子

帖子读下来了解到是因为跑alpha的时候为了校验稳健性，平台还会额外跑更小范围的环境里运行，具体大家可以去看原文。文中还提到一个关键的信息，那就是产生这个问题的底层逻辑是因为我们的alpha优秀的表现都是在低流动性的股票中获得。

文章中也给了两个方法，其实算一个吧，第一个是说类似rank(-assets)、1-rank(cap)，这些指标的表达式会导致alpha的权重向着流动性更强，或是更弱的一侧流动，让我们少用。核心是第二个方法，通过volume来充当流动性，把这个因子加上去来抑制低流动性的表现。

这里我尝试了文中的方法，代码如下：

oc = operating_income/cap;

gv = group_rank(volume,industry);

a = group_backfill(group_rank(oc,industry)*gv,subindustry,350);

b =ts_decay_linear(a,7);

trade_when(1,b,(oc)<0.05)

还是差点意思，最后我带data中找是否
- [code_template] `group_backfill(group_rank(ebitda/cap,industry),subindustry,350)`
- [code_template] `trade_when(1,a,(ebitda/cap)<0.05)`
- [code_template] `group_backfill(group_rank(operating_income/cap,industry),subindustry,350)`
- [code_template] `trade_when(1,a,(operating_income/cap)<0.05)`
- [code_template] `rank(cap)`
- [code_template] `group_rank(volume,industry)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[LOW_SHARPE]]
