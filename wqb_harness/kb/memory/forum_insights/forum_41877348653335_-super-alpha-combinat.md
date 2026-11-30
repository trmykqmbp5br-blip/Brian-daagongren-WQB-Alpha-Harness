---
title: "【经验分享】SUPER Alpha 组合表达式（Combination）的多时间尺度融合 — combo_a 与风险调整权重"
type: forum_insight
permalink: memory/forum_insights/forum_41877348653335_-super-alpha-combinat
item_id: 41877348653335
votes: 0
tags: [forum, high_turnover, low_fitness, low_sharpe, self_correlation]
---

# 【经验分享】SUPER Alpha 组合表达式（Combination）的多时间尺度融合 — combo_a 与风险调整权重

## Observations
- [summary] 接上一篇关于 Selection 的分享，这篇聊聊 Combination 表达式。如果说 Selection 决定了"选谁"，那 Combination 就是决定了"如何合作"。

一、组合的核心思路

我的组合表达式包含四个权重分量，最终通过
`scale()`
归一化后求和：

`w1 = combo_a(alpha, nlength=20, mode="algo1") # 短期
w2 = combo_a(alpha, nlength=160, mode="algo1") # 中期
w3 = combo_a(alpha, nlength=220, mode="algo1") # 长期
w4 = (ts_mean(returns, 126) / ts_std_dev(returns, 126))
/ reduce_powersum(self_corr(returns, 252), constant=2)

scale(w4) + scale(w2) + scale(w3) + scale(w1)`

二、三层时间尺度覆盖

用
`combo_a`
分别在 20、160、220 天三个尺度上计算组合权重，对应：

尺度

nlength

对应逻辑

短期

20 天

约 1 个月，捕捉近期信号变化趋势

中期

160 天

约 8 个月，平滑中期波动

长期

220 天

约 11 个月，锁定长期稳健信号

三个尺度的信号叠加，确保组合既能及时响应短期变化，又不至于在中期和长期维度上丢失方向感。

三、风险调整权重 w4

这是一个自定义的风险-收益比打分：

`w4 = (ts_mean(returns, 126) / ts_std_dev(returns, 126))
/ reduce_powersum(self_corr(returns, 252), constant=2)`

分子
：126 天滚动 Sharpe Ratio，衡量子因子近半年的风险调整收益

分母
：252 天收益自相关的 L2 范数（平方和的平方根），衡量一年内的自相关程度

本质上，这个分量"奖励"高 Sharpe 且自相关低的子因子——因为自相关高的信号往往是"假稳定"，OS 表现大概率会漂移。

四、为什么用 scale() + 求和而不是加权平均？

`scale()`
将每个分量归一化到相似的数量级，然后直接求和。相比手动设定权重比例，这种方式让数据本身决定每个分量的贡献度，减少了主观参数调优的过拟合风险。

五、实战效果

在 EUR TOP2500 / decay=3 / CROWDING neutralization 的设置下：

指标

IS

Test (2Y)

Sharpe

5.30

5.21

Fitness

5.03

5.09

Turnover

0.152

0.151

Max DD

1.36%

0.75%

组合在 IS 和 Test 期间的表现高度一致，没有出现明显的过拟合衰减。

小结

Combination 的设计要平衡三个维度：
- [code_template] `ts_mean(returns, 126) / ts_std_dev(returns, 126))`
- [code_template] `scale(w4) + scale(w2) + scale(w3) + scale(w1)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
