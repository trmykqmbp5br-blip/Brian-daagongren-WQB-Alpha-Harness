---
title: "【alpha经验】特质反转×STAT中性化：全场最高 sh 3.47 的中性化域选择拆解"
type: forum_insight
permalink: memory/forum_insights/forum_45082285869591_-alpha-stat-sh-3
item_id: 45082285869591
votes: 0
tags: [forum, high_turnover, low_fitness, low_sharpe, low_sub_universe_sharpe, low_2y_sharpe]
---

# 【alpha经验】特质反转×STAT中性化：全场最高 sh 3.47 的中性化域选择拆解

## Observations
- [summary] 写在前面
这条矿的 Sharpe 是全场历史最高的 3.47，但它的故事不是"挖到了一个好字段"，而是一个
中性化域选择
的教学案例：同一个表达式骨架，INDUSTRY 中性化下 sh 2.71、2Y 1.38 恒死；换到 STAT 下 sh 3.21、2Y 1.68 破锁；再把窗拉长到 756，sh 3.47、2Y 1.85。三级升级，每一级都只动了一个轴。把字段、经济逻辑、每层算子和定律写清楚。
1、结果先行
表达式（FASTEXPR）：
`-quantile(
ts_rank(ts_backfill(pv47, 120), 252),
driver = uniform
) @ neutralization=STAT, decay=25, maxTrade=OFF`
指标 值 门槛 结果
Sharpe 3.47 1.58 PASS（全场历史最高）
Fitness 1.64 1.00 PASS
2Y Sharpe 1.85 1.58 PASS
Sub-Universe Sharpe 2.08 — PASS
Turnover 38 – 41% — 高换手反转
Self-Corr 0.315 < 0.7
PASS（本地实测） 升级链
（三级）：级 当级钥匙
Sharpe Fitness 2Y
1 INDUSTRY 基座（rank252 反 × d30） 2.71 — 1.38 ✗ 2
换 STAT 中性化 + maxTrade OFF + d25
3.21 1.44 1.68 ✓ 3
窗拉长 252→756
3.47 1.64 1.85 ✓
注意第三级：窗越长 sh/fit/2Y 全单调升。这不是过拟合的尖峰，是反转纯度随窗长提升——第五节展开。
2、字段：特质收益（specific return）是什么
pv47 数据集的核心字段是
特质收益
——用风险模型（BARRA/UBER 类）从个股日收益里剥离系统性因子后剩下的残差收益率。它回答的问题是："这只股票今天涨了 3%，有多少是市场/行业/风格给的，有多少是它自己的？"
经济学假设（这个 alpha 到底在赚什么钱）：
短期反转异象
。近期特质收益跑得高的股票，未来系统性地跌回去——这不是风险补偿，而是流动性提供者溢价：知情交易者冲击造成Temporary价格压力，做市商和逆向交易者承接了这份压力，理应获得补偿。做多"近期特质收益低"、做空"近期特质收益高"，赚的就是这份溢价。
方向即证据：特质收益正号实测全负，反号全正，没有模糊地带——和所有经典反转异象一样，方向从来不是拟合出来的。
3、骨架逐算子拆解：每一步为什么这么写
从内往外读：
第 1 层 ts_backfill(x, 120)
—— 覆盖率桥。残差收益依赖风险模型每日回归，部分小票某些日子没有输出。120 天回填把洞填平。财报/模型类字段不做 backfill 直接上时序算子，NaN 传播会吃掉大半截面（本矿实测 bf60/189/252 全同值——覆盖率稳定时 backfill 窗口不敏感，但它必须在）。
第 2 层 ts_rank(x, 252)
—— 一年时序分位。为什么用 rank 不用 sum/mean？实测 sum(5) 1.55、sum(21) 0.98、mean(252) -0.43——
平滑即死
。反转信号的信息全在尾部：rank 保留"今天在一年里排第几"的相对位置，sum/mean 把尾部信息平均掉了。这条是本矿唯一的活壳。
第 3 层 quantile(…, driver=uniform)
—— 均匀分位映射。gauss 2.67 ≈ uniform 3.21 之外还要注意：gauss 版 2Y 1.44 死（WARNING），uniform 版 2Y 1.68 活。残差/反转域里 uniform 是反转律的第 5 证——但别把这条当通用结论，driver 是字段域属性不是全局属性。
- [code_template] `ts_rank(ts_backfill(pv47, 120), 252)`
- [code_template] `ts_backfill(x, 120)`
- [code_template] `ts_rank(x, 252)`
- [code_template] `quantile(…, driver=uniform)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
