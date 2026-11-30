---
title: "数据不全导致Weight concentrated的问题讨论"
type: forum_insight
permalink: memory/forum_insights/forum_28231390306071_-weight-concentrated
item_id: 28231390306071
votes: 0
tags: [forum, concentrated_weight]
---

# 数据不全导致Weight concentrated的问题讨论

## Observations
- [summary] 【问题】

在新兴市场跑代码时发现，经常遇到两种数据不全导致Weight concentrated的问题
1. 在个别天上数据不全，导致Weight concentrated

2.在开始年份部分数据不全，导致Weight concentrated

【解决方法】：
针对问题1，常用的处理 NAN的方式基本都能解决：
to_nan 将nan转化为0
ts_backfill ，ts_decay填充数据
group_backfill，group_extra 针对group均值进行填充

问题2则相对棘手，
官方论坛
提供的解决方法是忽略掉最开始数据过少的时间段：

Try
: group_count(is_nan (a),market)> 40 ? a:nan.  This operator detects an abnormal drop in the count due to missing data in short horizon.

但尝试后发现，似乎通常都没有效果（AMR市场，delay 1，INDUSTRY ， decay 0）
尝试了不同group：market，sector，country ；不同数值50，100，150，200；is_not_nan和is_nan，
但都没有解决该问题
（欢迎讨论）

a = group_rank(ts_scale(mdl39_12_val_mo_sector_rank,240), industry);

group_count(is_not_nan(a),market)> 100 ? a:nan

回测结果与原始信号完全相同：

于是考虑通过一个微小的高覆盖度噪声填补掉最开始时间段数据过少的情况，
利用group_extra和Neutralization都是group平均，去除掉剩余nan的影响
利用add(x,y,filter = true)添加噪声             #直接相加也可，最开始的时候没有group_extra，所以需要这一步填充nan

a = group_rank(ts_scale(mdl39_12_val_mo_sector_rank,240), industry);

b = group_extra(a,1,industry);

t=ts_mean(returns, 20);          # 噪声项

add(b, 0.0001*group_rank(-t, industry),filter = true)

<
- [code_template] `group_count(is_nan (a),market)`
- [code_template] `group_rank(ts_scale(mdl39_12_val_mo_sector_rank,240), industry)`
- [code_template] `group_count(is_not_nan(a),market)`
- [code_template] `group_extra(a,1,industry)`
- [code_template] `ts_mean(returns, 20)`
- [code_template] `group_rank(-t, industry),filter = true)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[CONCENTRATED_WEIGHT]]
