---
title: "【Alpha Idea】通过AI指导进行PB_ROE策略的其他尝试"
type: forum_insight
permalink: memory/forum_insights/forum_37302616759959_-alpha-idea-ai-pb_roe
item_id: 37302616759959
votes: 0
tags: [forum, general]
---

# 【Alpha Idea】通过AI指导进行PB_ROE策略的其他尝试

## Observations
- [summary] 我的灵感来自于另外一个帖子

https://support.worldquantbrain.com/hc/en-us/community/posts/19377705303063--Alpha%E7%81%B5%E6%84%9F-PB-ROE%E6%A1%86%E6%9E%B6%E5%AE%9E%E8%B7%B5

百度查了一下基于PB_ROE的GARP策略,得到了这个策略常用的三个指标

PB/ROE/PEG

然后通过询问AI看能否获得新的思路

但通过通过AI给打分的思路实际测试了下,效果不佳,这里就不细说了,我分析是因为线性加权主要十分看原始因子的质量,原始因子好,表现就好,原始因子差,加权后表现就差

这是AI的说法

所以,目前我有两个思路,

1,是一个是提高原始因子的质量,

2,改变加权的方式,

在提高原始因子表现方面尝试了很多方式,测试了很多地区,最终看上去数据不错的是在EUR地区,

我对ROE因子的评分方式修改了下,用sigmoid比线性的函数更加平滑,所以用sigmoid进行了处理,最终的公式和表现

winsorize(ts_backfill(sigmoid(return_equity),120),std=4)

在这个基础上,我思考了一个结合这几个因子的方式,因为ROE的表现本身有不错的表现,可以把ROE因子作为主要信号,其他的PB和PEG作为筛选信号,就用trade_when函数,AI也同意我的看法,至少逻辑上行得通

总之在这个基础上我尝
- [code_template] `winsorize(ts_backfill(sigmoid(return_equity),120),std=4)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
