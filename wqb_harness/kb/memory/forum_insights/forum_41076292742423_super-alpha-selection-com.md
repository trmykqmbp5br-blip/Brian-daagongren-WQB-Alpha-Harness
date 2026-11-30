---
title: "SUPER Alpha 构建实战：Selection 与 Combo 表达式设计策略"
type: forum_insight
permalink: memory/forum_insights/forum_41076292742423_super-alpha-selection-com
item_id: 41076292742423
votes: 0
tags: [forum, low_fitness, low_sharpe, concentrated_weight, self_correlation]
---

# SUPER Alpha 构建实战：Selection 与 Combo 表达式设计策略

## Observations
- [summary] 最近在搭建 SUPER Alpha 过程中踩了不少坑，也总结了一些 Selection 和 Combo 表达式的设计思路，分享出来希望能帮到正在摸索的朋友，也欢迎大佬指正。

一、Selection：不是筛得越多越好

Selection 表达式决定了 SUPER Alpha 的"食材"质量。核心体会是：每个条件都要有明确的经济学/统计学动机，而不是堆条件凑数。

1.1 基础过滤
- not(own)：不选自己的 Alpha（避免循环引用）
- not(in(classifications, "POWER_POOL"))：排除 Power Pool（信号可能不稳定）
- in(classifications, "ATOM")：只选单数据集 Alpha（结构简单，可解释性强）
- operator_count < 5：控制复杂度，防止过拟合

1.2 持仓结构约束
不是随意设区间，而是根据目标市场容量来定。比如 EUR/TOP2500 下用 (long_count > 1200 && long_count < 1400) 接近市场中性，覆盖面广。这样做出来的 SUPER Alpha 持仓约 1400/1400，收益曲线非常平滑，最大回撤只有 1.36%。

1.3 Prod Correlation：最关键的指标
prod_correlation > 0 && prod_correlation < 0.7 这个区间很关键：
- > 0 保证信号方向与生产池一致（正期望）
- < 0.7 保证不过度冗余（通过自相关性检查才有意义）
如果想更有"差异化"，可以收紧到 < 0.45。

1.4 离散参数比你想象的更重要
decay == 0 || decay == 7 || decay == 8 || decay == 13 || decay == 25 || decay == 30
通过大量实验发现，某些 decay 值天然适配特定数据集的信号衰减特性。与其设一个连续区间，不如用离散枚举来精准锁定已验证有效的那几个值。

二、Combo：三种聚合模式的对比

2.1 基础版：combo_a(alpha)
最简洁的方式，适合快速验证 selection 质量。一个基于此的 SUPER Alpha（EUR/TOP2500）做到了 Sharpe 5.88，Fitness 5.29，测试集 Sharpe 4.93。

2.2 进阶版：combo_a + algo 模式
combo_a(alpha, nlength = 40, mode = 'algo1')
algo1 模式对不同信号持续期的适应性更好，尤其适合持仓周期差异大的子 Alpha 混合。

2.3 高阶版：多时间窗口加权融合
w1 = combo_a(alpha, nlength = 40, mode = 'algo1');
w2 = combo_a(alpha, nlength = 100, mode = 'algo1');
w3 = combo_a(alpha, nlength = 160, mode = 'algo1');
scale(w1) + scale(w2) + scale(w3)

核心思路是时间维度的分散化：
- 40天窗口 → 捕捉近期信号动量
- 100天窗口 → 中期均衡视角
- 160天窗口 → 锚定长期趋势
三个尺度叠加后 scale() 归一化再求和，有效平滑了不同市场环境下的表现波动。用这个策略做出来的 SUPER Alpha Sharpe 5.01，测试集 Sharpe 5.35，样本外稳定性非常好。

三、几个血泪教训

1. Truncation 不宜过大：SUPER Alpha 本身已是多信号合成，过大的 truncation（>0.08）会放大子 Alpha 的尾部噪声，建议 ≤ 0.04-0.07
2. Self-correlation 要严格：子 Alpha 之间的自相关性如果 > 0.44，聚合后的 SUPER Alpha 容易出现冗余，建议卡在 ≤ 0.44
3. Selection Limit 不是越大越好：50-100 个优质子 Alpha 通常优于 200 个平庸的
4. 先跑 IS，再调参数：不要一开始就追求完美，用 comb
- [code_template] `scale(w1) + scale(w2) + scale(w3)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[LOW_FITNESS]]
