---
title: "新手用大白话拆了一遍 CIR 模型 Alpha，终于搞懂 power、ts_mean、quantile 每一步在干什么"
type: forum_insight
permalink: memory/forum_insights/forum_40321272762391_-cir-alpha-pow
item_id: 40321272762391
votes: 0
tags: [forum, general]
---

# 新手用大白话拆了一遍 CIR 模型 Alpha，终于搞懂 power、ts_mean、quantile 每一步在干什么

## Observations
- [summary] Link：
https://support.worldquantbrain.com/hc/en-us/community/posts/21473777737623--Alpha%E7%81%B5%E6%84%9F-Cox-Ingersoll-Ross-model

`rt = power(fnd6_intc,2); b = ts_mean(rt,22); o = ts_std_dev(rt,20); drt = -(ts_delta(b - rt,22)/22) + o*ts_delta(sqrt(rt),8)/8*quantile(returns, driver = gaussian, sigma = 1); group_backfill(group_rank(drt,sector),market,350);`

fnd6_intc；这个是利息资本化；

借贷的钱用于开发、建设等用途，只要还在开发当中，这笔贷款所产生的利息，全部计入资本成本，也就是：
建设期间
（贷款利息 → 资本化 → 当成本），所以利息资本化上升，指在扩展建设中。

只有在建设完工后，才转为财务支出的利息费用，也就是：
完工之后
（同一笔贷款，利息 → 费用化 → 当支出），利息资本化下降，一般指项目完工，以及即将产生收入。

下降的几种情况：

情况

资本化利息怎么变

一个项目完工

断崖归零
（不是慢慢降）

公司有 3 个项目，完工了 1 个

降了 1/3（阶梯式下降）

还在建，没还本金（到期一次还）

不降
，一直维持到完工

重点是，
完工那一刻是利润表最痛的时候
，利息资本化归零，当前扩张阶段结束，利润表将承压（利息从资产成本转到费用）利息费用、折旧费
同时出现
：

建设中：利润 = 收入 - 运营成本 （利息藏起来了）

完工后：利润 = 收入 - 运营成本 - 利息费用 - 折旧费 （双杀）
- [code_template] `ts_mean(rt,22)`
- [code_template] `ts_std_dev(rt,20)`
- [code_template] `ts_delta(b - rt,22)/22) + o*ts_delta(sqrt(rt),8)/8*quantile(returns, driver = gaussian, sigma = 1)`
- [code_template] `group_backfill(group_rank(drt,sector),market,350)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
