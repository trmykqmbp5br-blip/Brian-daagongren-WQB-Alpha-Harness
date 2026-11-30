---
title: "Robust / Sub-universe Sharpe Fail 排查清单：覆盖优先，中性化最后"
type: forum_insight
permalink: memory/forum_insights/forum_43806207006999_robust-sub-universe-sharpe-fai
item_id: 43806207006999
votes: 0
tags: [forum, low_fitness, low_sharpe, low_sub_universe_sharpe, low_robust_universe_sharpe, concentrated_weight, low_margin]
---

# Robust / Sub-universe Sharpe Fail 排查清单：覆盖优先，中性化最后

## Observations
- [summary] Sharpe 和 Fitness 达标、Margin 也够，结果 Robust universe 或 Sub-universe 一项 Fail 卡住提交，是回测后期最磨人的场景。这里给一份按概率排序的排查清单，而不是一上来就重写表达式。

第一排查：覆盖率。
Sub-universe Fail 的第一嫌疑永远是覆盖——表达式中某个数据字段在高频桶或小市值桶几乎没有有效值，排序在那些桶里退化成"少数股票之间的近亲排序"。验证方式：把表达式拆成单字段回测，看每个字段在失败桶里的覆盖占比。若是覆盖问题，先回填（ts_backfill / group_backfill），再谈逻辑。

第二排查：单边持仓。
Robust universe Fail 常见于信号只押一边——只做多或只做空，截面排序被极值权重主导，在鲁棒宇宙里稳定性崩坏。验证方式：看多空两侧的权重分布和分年收益贡献。若是一边倒，用 scale(x, longscale, shortscale) 约束两侧规模，或检查中性化是否把一侧清空。

第三排查：极端权重。
个别股票权重过大（>10%），会把整个组合的鲁棒性压在一两只股票上。验证方式：看 weight concentration 警告的明细。应对：winsorize 截尾、拉长平滑窗口、或设置层加大截断。

第四排查：时间分段。
两个指标都是按子区间计算再汇总的。某个子区间（比如某一年的某个月）出现极端表现，也会把整段拉成 Fail。验证方式：看分年/分季度的 Sharpe 分解，找到拖后腿的区间，再决定是数据覆盖问题还是该区间本身逻辑失效。

第五排查：中性化组合。
同一表达式换一组中性化维度，有时 Robust 和 Sub-universe 双双由 Fail 转 Pass——因为暴露在某个风格因子上的风险恰好被另一组维度中和掉了。这是成本最低的尝试，建议在改表达式之前先扫一遍中性化组合。

顺序很重要：先覆盖、再单边、再权重、再分段，最后才是改中性化——倒过来很容易在改了一堆表达式之后发现根因只是覆盖。
- [code_template] `scale(x, longscale, shortscale)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[LOW_FITNESS]]
