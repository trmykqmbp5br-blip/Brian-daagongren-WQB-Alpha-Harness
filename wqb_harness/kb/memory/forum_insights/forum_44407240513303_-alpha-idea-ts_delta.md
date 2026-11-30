---
title: "【Alpha Idea】分析师预期的慢扩散：ts_delta预期修正因子族"
type: forum_insight
permalink: memory/forum_insights/forum_44407240513303_-alpha-idea-ts_delta
item_id: 44407240513303
votes: 0
tags: [forum, high_turnover, low_fitness, low_sharpe, low_margin]
---

# 【Alpha Idea】分析师预期的慢扩散：ts_delta预期修正因子族

## Observations
- [summary] 一、写在前面

金融学里有个经典现象叫PEAD（盈余公告后漂移）和分析师修正漂移：分析师上调或下调盈利预期后，价格不会一步到位，而是沿着修正方向继续漂移几周到几个月。原因是信息扩散有摩擦——机构研究、散户跟随、被动调仓是分批进行的。

这个现象在BRAIN平台上可以用一个极其简单的结构捕捉：对分析师预期字段取时序差分，再做排名。我用这个思路跑出了10个已提交alpha，跨IND、GBR、USA、TWN四个区域，其中IND那个margin做到46bp、turnover只有4.2%。

代表因子：

- Vk0vo2wG（IND，star_rev预期）：Sharpe 1.92，margin 46.2bp，turnover 4.2%
- 0mpAnwJG（GBR，anl69半年度预期）：Sharpe 1.80，margin 30.3bp
- QPGYeb9w（USA，相对兴趣分）：Sharpe 1.95，margin 23.8bp
- A13Ma0eQ（TWN，anl4 EPS高点预期）：Sharpe 2.34，margin 15.3bp
- om2J3wPm（IND，star_new EPS）：Sharpe 1.92，margin 16bp
- 3qA9xXeZ（TWN，anl4销售预期）：Sharpe 2.05，margin 16.5bp

二、核心Idea：为什么"变化"比"水平"更重要

2.1 水平值已被定价，变化才是新信息

分析师预期的绝对水平（比如EPS预测2.5元）市场早就知道了，直接用预期水平选股赚的是静态价值/成长的钱，拥挤且PC高。真正的新信息是"预期从2.3修到2.5"这个变化量（ts_delta），它对应一次真实的信息事件，价格还在消化的路上。

2.2 漂移的方向就是修正方向

上调（delta为正）→后续收益为正；下调（delta为负）→后续收益为负。这个逻辑在多空两端都成立，且做空端在新兴市场往往更强——下调引发的抛售是连锁的（止损、风控平仓、被动剔除）。

2.3 为什么margin普遍很高

分析师预期更新频率低（周度/月度/事件驱动），ts_delta信号天然稀疏，排名后持仓稳定，turnover普遍4%-12%。低频信号+长周期排名=高margin，这是数据特性决定的。

三、三个递进版本

3.1 极简版：delta+双排名（Vk0vo2wG，margin 46bp）

rank(ts_rank(ts_delta(ts_backfill(star_rev_smart_estimate_fy1, 66), 44), 378))

设置：MARKET中性化，IND TOP500 D1，Decay=66
指标：Sharpe 1.92 / Fitness 1.69 / Turnover 4.2% / Margin 46.2bp

逐层看：
1. ts_backfill(66)：预期数据有空洞，约3个月回填窗口
2. ts_delta(44)：44天（约2个月）的预期变化量——这是核心信息项
3. ts_rank(378)：378天（约1.5年）的长周期时序排名，把变化量放到历史语境里，回答"这次修正在过去一年半算强还是弱"
4. 外层rank：截面排名
5. Decay=66：和delta窗口匹配的长衰减，进一步压换手

两层排名（时序+截面）是这个因子稳的关键：时序排名解决"变化大小的历史可比性"，截面排名解决"跨股票可比性"。

3.2 反向版：下调预期反转（0mpAnwJG，GBR）

-ts_rank(ts_delta(anl69_best_cur_fiscal_semi_year_period, 135), 50)

设置：GBR TOP700，Decay=10
指标：Sharpe 1.80 / margin 30.3bp / turnover 5.6%

注意最前面的负号。anl69半年度预期字段的定价方向和star_rev相反，或者说在GBR市场这个字段呈现"过度反应后回归"——大幅下修后反而反弹。这提醒
- [code_template] `rank(ts_rank(ts_delta(ts_backfill(star_rev_smart_estimate_fy1, 66), 44), 378))`
- [code_template] `ts_backfill(66)`
- [code_template] `ts_delta(44)`
- [code_template] `ts_rank(378)`
- [code_template] `ts_rank(ts_delta(anl69_best_cur_fiscal_semi_year_period, 135), 50)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
