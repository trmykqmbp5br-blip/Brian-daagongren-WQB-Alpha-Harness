---
title: "【VF 0.9+顾问分享】新人常见误区之Under Fitting （欠拟合）"
type: forum_insight
permalink: memory/forum_insights/forum_30192357731607_-vf-0-9-under-fittin
item_id: 30192357731607
votes: 0
tags: [forum, high_turnover, low_fitness, low_sharpe, low_margin]
---

# 【VF 0.9+顾问分享】新人常见误区之Under Fitting （欠拟合）

## Observations
- [summary] 春节期间有些懈怠了，回来收收心继续搬砖，并且给新人分享一些常见容易忽视的地方

一、【Fitting】

在很多培训中老师都有讲过 不要过拟合，Over fitting。在本文中就不在赘述了，总之一句话 when you feels not right, it is not right! 但往往新手顾问找到可以提交的alpha 以后就直接提交了，这也错失了很多提高alpha 表现从而提高value factor的机会

总结我常见的fitting方式包括：

1. 改变天数 Days、Std 等Operator里面的天数

这部分没有太多的技术含量，通过有意义的天数进行替代，最简单的办法是都试一遍 5、22、60、120、240等。当然有经验的同学可以根据数据特性来进行有针对性的调优，比如季度更新频率的数据在ts backfill 5显然是没有意义的。

2. 更改Universe, 中性化，decay等setting里的参数

这里也可以暴力替换，自己维护一个不同region的universe、中性化的表即可。在实操中注意第一步里替换了天数等可以选择2-5个作为表达式进行回测，一方面multi simulation要大于1个alpha才可以。

3.针对特定情况（比如高换手率）的fitting

一个很好用但容易被忽视的工具 PnL Visualization, 默认大家可以看到的是PnL的曲线，点击右上角的下拉菜单还可以看到不同时间的换手率，sharpe等数值。

尤其有用的是turnover，但你看到在某一个时间这个alpha出现了剧烈的turnover的升高，很有可能是那段时间的数据有误，可以通过以下方式进行规避。（但group count是genius operator 部分人可能没有）

trade_when(group_count(alpha,market)>个数，alpha，0)

另外在手工回测的时候也可以勾选visulization选项（simulate按钮旁）这样也可以在pnl图上获取更多的信息（行业分布、市值分布、国家分布等）

此外降低turnover的常见方法包括  ts_decay_linear 等函数，尤其是平台最新推出的含有关键词tvr的operator，虽然可能会降低Sharpe，但降低tvr后可以提高fitness和margin  找到一个合理的平衡点即可。

需要注意的是这些operator需要配合scale使用，即 Operator（Scale(Alpha), Scale(Volume 如adv20）， 其他参数）

二、【Fitting与Robust Testing】

Value Factor本质是看OS的表现，那如果你的alpha可以在不同的universe 不同的中性化条件下都有不错的表现，也侧面证明了这个alpha本身是有很好的意义的，那也可以放心提交。

通过以上的步骤二，可以观察这个alpha在不同setting下的表现，从而进行判断是否提交该alpha

以下是一些代码供参考

#获取alpha的表达式, 用来参考基线，并获取表达式

`target_id = 'alpha id' alpha_result = get_simulation_result_json(s,target_id) print('EXPRESSION:',alpha_result['regular']['code']) decay = alpha_result['settings']['decay'] neut = alpha_result['settings']['neutralization'] uni = alpha_result[`
- [code_template] `trade_when(group_count(alpha,market)>个数，alpha，0)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
