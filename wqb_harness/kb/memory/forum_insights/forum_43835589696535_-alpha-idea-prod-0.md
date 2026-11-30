---
title: "【Alpha Idea】从一张丑表到一个 PROD=0 的提交：flag 减杠杆的完整过程"
type: forum_insight
permalink: memory/forum_insights/forum_43835589696535_-alpha-idea-prod-0
item_id: 43835589696535
votes: 0
tags: [forum, high_turnover, low_fitness, low_sharpe, concentrated_weight, self_correlation]
---

# 【Alpha Idea】从一张丑表到一个 PROD=0 的提交：flag 减杠杆的完整过程

## Observations
- [summary] 1. 核心 Idea

前两天想起来一思路，我尝试把账号历史里的 alpha 全拖出来，统计每个字段在表达式里出现的次数。分析之后发现自己历史提交，pv 头部那几个字段加起来被 70 多万条 alpha 用过。也就是说我之前琢磨的 vwap 反转、close 位置这些方向，生产池里早就站满了人，prod 0.93-0.96 一点都不冤。

顺带我发现，自己交上去的一些因子存在都是 fundamental6 加 pv1 这一个组合的情况。等于同一个思路，我换着花样交了很多遍。问题不是"哪个字段强"，而是我的提交在数据集层面全挤在同一个格子里。

2. 数据处理

后来在 GitHub 上看到一个公开仓库挂的金牌模板，就一行：

```

rank(anl4_capex_flag) - rank(assets/liabilities_curr)

```

anl4_capex_flag 是分析师资本开支预期的方向标记（analyst4，覆盖率 0.85），后面那个是流动杠杆（fundamental6，覆盖率 0.50）。说实话我一开始是不信的——公开的东西凭什么是蓝海？但它有个特点说服了我：这是两个数据集的交互，而我的"数据集对"矩阵里，这个格子是空的。

处理上没做什么花活。两个 rank 各自截面排名，量纲问题自动消失，标准化都是白送的。杠杆那个分母本来该加 0.0001 防零，后验发现加了不加对 rank 结果没影响——rank 对单调变换不敏感，这也是这个写法的省心之处。

3. 实现方式

```

rank(anl4_capex_flag) - rank(assets/liabilities_curr)

```

真的就这一行。没有任何时间序列算子，换手 2.89%——深埋在 fitness 公式 0.125 的地板下面，Fitness 几乎是白送的。Settings 用的 SUBINDUSTRY 中性化、decay 6、truncation 0.08，没有特殊调整。

结果：Sharpe 1.69，Fitness 1.26，8 项检查全过。金字塔还匹配了两个类别：USA/D1/FUNDAMENTAL ×1.1 加 ANALYST ×1.2。

中间有个插曲值得说。模拟时附带的 check 蹦了个 PROD_CORRELATION 失败，我的自动管线一看失败就直接归档——这条 alpha 差点被我自己写的脚本埋掉。幸好前一周刚吃过一样的亏（另一条也是模拟时报 prod 挂，手动一查发现池子相关值根本还没算完），这次忍住没删，几个小时后手动复查了一次：8 PASS，0 FAIL。池子里真没有它的近亲。当天提交，过了。

4. 潜在抽象的模板

这条往下抽象，我觉得是三个可以换皮重用的接口：

信源对：rank(预期 A) − rank(约束 B)。要点是 A 和 B 必须来自不同数据集、最好是不同更新节奏的——分析师按事件更新，杠杆按季更新，两个信源不但独立，周期还错开。同骨架换字段：上修 flag 减信用风险、营收修正减违约概率，我已经排了十几条在队列里等验证。

低换手带：任何换手深埋在 0.125 下面的形状，Fitness 都是白送的。做慢信号的人少，不只是审美问题——backfill、季报滞后、还要防 LOW_TURNOVER 触底，麻烦确实是门槛，但麻烦就是护城河。

数据集对矩阵：把自己的提交历史画成数据集×数据集的矩阵，找空格。我的 28 条铺完之后，空格全在 analyst 交互和 model/news 类。现在的挖掘队列就是照着空格排的。

5. 改进迭代与思考

&nbs
- [code_template] `rank(anl4_capex_flag) - rank(assets/liabilities_curr)`
- [code_template] `rank(预期 A) − rank(约束 B)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
