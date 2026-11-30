---
title: "Superalpha combo框架"
type: forum_insight
permalink: memory/forum_insights/forum_33896439614231_superalpha-combo
item_id: 33896439614231
votes: 0
tags: [forum, low_fitness, low_sharpe, self_correlation]
---

# Superalpha combo框架

## Observations
- [summary] 最近，在社群中发现很多刚开始组sa的顾问，不清楚combo的具体选择方式，楼主在sac比赛期间与weijie老师交流了一下combo的思路，因此发出来抛砖引玉。

首先，我理解的combo思路分两个部分：先是筛选，然后才是组合。

第一步：筛选是为了过滤掉一些狭义的厂（即：数据只有几个月甚至几天的因子），不建议用来过滤其它alpha指标：毕竟只看pnl过去的表现与未来没有统计相关性。

过滤狭义的厂的combo是：stats=generate_stats(alpha);if_else(ts_std_dev(stats.returns,250)>0,[your_combo],0)。部分用户也希望能够过滤广义的厂（后期pnl变平的alpha）：stats=generate_stats(alpha);if_else(rank(ts_std_dev(stats.returns,250))>0.5,[your_combo],0)，0.5是一个任意的取值，可以自行修改。

第二步，即上述combo中【yourcombo】的部分，比较常见的1（等权）和combo_a。combo_a是wq提供的基于机器学习算法的组合方式，分为algo1\algo2\algo3三种，默认algo1。有人（我）猜测它们能够依次对应3种比较常见的多因子组合方式：最小相关性组合、等风险贡献组合、最小波动率组合，但没有证据（因为weijie老师说他从来不用combo_a），欢迎大家一起考证。

有大佬提出：参考随机森林的优化方法，将3种算法的结果归一化（scale）然后组合（加）起来，能够增加优化效果，同时采用不同的nlength，能够捕捉alpha不同周期层面的特征。如：scale(combo_a(alpha,mode=’algo1’,nlength=40))+ scale(combo_a(alpha,mode=’algo1’,nlength=160))+ scale(combo_a(alpha,mode=’algo1’,nlength=250))

根据数学原理，1（等权）是机会最大的组合。意思就是：从sharpe和fitness表现来看，大多数combo都是花里胡哨不如等权的（要么就是与等权差不多）。因此推荐大家优先使用等权组合（划重点！）。

除了等权以外，如combo_a等组合方式都是用alpha过去的表现预测未来（没有经济学意义支撑的预测），因此其稳健性自然大多数时候不如等权——这还只是在使用相关性与波动率的情况下，如果用sharpe或者收益率直接筛选，过拟合必然更加严重。基于相关性与波动率的组合方式除了combo_a，还有1/ts_std_dev(stats.returns,252)（风险平价组合），1/reduce_powersum(stats,returns,constant=2)（相关性平方和倒数）：

`["combo_a(alpha)", 'combo_a(alpha,mode=\'algo2\')', 'combo_a(alpha,mode=\'algo3\')', 'stats = generate_stats(alpha); 1/ts_std_dev(stats.returns,252)', ‘1/reduce_powersum(stats,returns,constant=2)’]`

最后，组合时务必注意：非chn市场不建议做空任何wq因子。最好能确保你的combo表达式在任何情况下都不会给alpha一个负权重。

附录：遍历combo_a的组合方式

`def combo_a_com`
- [code_template] `if_else(ts_std_dev(stats.returns,250)>0,[your_combo],0)。部分用户也希望能够过滤广义的厂（后期pnl变平的alpha）：stats=generate_stats(alpha)`
- [code_template] `if_else(rank(ts_std_dev(stats.returns,250))>0.5,[your_combo],0)`
- [code_template] `scale(combo_a(alpha,mode=’algo1’,nlength=40))+ scale(combo_a(alpha,mode=’algo1’,nlength=160))+ scale(combo_a(alpha,mode=’algo1’,nlength=250))`
- [code_template] `ts_std_dev(stats.returns,252)（风险平价组合），1/reduce_powersum(stats,returns,constant=2)`
- [code_template] `ts_std_dev(stats.returns,252)', ‘1/reduce_powersum(stats,returns,constant=2)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[LOW_FITNESS]]
