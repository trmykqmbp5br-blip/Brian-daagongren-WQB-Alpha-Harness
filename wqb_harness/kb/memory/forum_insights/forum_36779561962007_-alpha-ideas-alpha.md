---
title: "可以参考的Alpha ideas，可以产出多个可提交的alpha因子，适合user阶段"
type: forum_insight
permalink: memory/forum_insights/forum_36779561962007_-alpha-ideas-alpha
item_id: 36779561962007
votes: 0
tags: [forum, general]
---

# 可以参考的Alpha ideas，可以产出多个可提交的alpha因子，适合user阶段

## Observations
- [summary] `模板一：使用数据库中Type类型为Vector的数据集进行回测 my_group = market;  ## 按"市场"进行分类 my_group2 = bucket(rank(cap),range='0,1,0.1'); ## 创建10个市值分组，用于后续的风险控制 alpha= rank( group_rank(ts_decay_linear(volume/ts_sum(volume,252),10),my_group)* ##成交量衰减因子 group_rank(ts_rank(vec_avg ( {variable } ),5 ),my_group)* ## 技术指标动量因子 group_rank(-ts_delta(close,5),my_group)); ## 价格反转因子 trade_when(volume>adv20,group_neutralize(alpha,my_group2),-1) 模板二：使用数据库中Type类型为Matrix的数据集进行回测，删掉了vec_avg这个公式，因为这个公式只支持vector的数据类型 my_group = market; my_group2 = bucket(rank(cap),range='0,1,0.1'); alpha=rank(group_rank(ts_decay_linear(volume/ts_sum(volume,252),10) ,my_group)*group_rank(ts_rank( {variable },5 ),my_group)*group_rank(-ts_delta(close,5),my_group)); trade_when(volume>adv20,group_neutralize(alpha,my_group2),-1) 模板三：把ts_delta(close,5)修改为： (ts_delay(close,5) - close)/ts_delay(close,5) 这个修改使第三个因子从 绝对价格反转 变成了 收益率反转 ，理论上更合理，更能捕捉基于百分比的均值回归效应。 my_group = market; my_group2 = bucket(rank(cap),range='0,1,0.1'); alpha=rank(group_rank(ts_decay_linear(volume/ts_sum(volume,252),10) ,my_group)*group_rank(ts_rank( {variable },5 ),my_group)*group_rank((ts_delay(close,5) - close)/ts_delay(close,5),my_group)); trade_when(volume>adv20,group_neutralize(alpha,my_group2),-1) 把上述模板用各大数据集都跑了后，至少能提交20个因子，是非常好的alpha ideas，在这里分享给大家`
- [code_template] `bucket(rank(cap),range='0,1,0.1')`
- [code_template] `rank( group_rank(ts_decay_linear(volume/ts_sum(volume,252),10),my_group)* ##成交量衰减因子 group_rank(ts_rank(vec_avg ( {variable } ),5 ),my_group)`
- [code_template] `group_rank(-ts_delta(close,5),my_group))`
- [code_template] `trade_when(volume>adv20,group_neutralize(alpha,my_group2),-1)`
- [code_template] `rank(group_rank(ts_decay_linear(volume/ts_sum(volume,252),10) ,my_group)*group_rank(ts_rank( {variable },5 ),my_group)`
- [code_template] `trade_when(volume>adv20,group_neutralize(alpha,my_group2),-1) 模板三：把ts_delta(close,5)修改为： (ts_delay(close,5) - close)/ts_delay(close,5)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
