---
title: "【工作流分享】Gold可用的Super Alpha挖掘策略"
type: forum_insight
permalink: memory/forum_insights/forum_39253260827543_-gold-super-alpha
item_id: 39253260827543
votes: 0
tags: [forum, high_turnover, low_fitness, low_sharpe, self_correlation]
---

# 【工作流分享】Gold可用的Super Alpha挖掘策略

## Observations
- [summary] -------------------------------------

分享一个我用了一个月的super alpha挖掘工作流，适合跟我一样处于Gold阶段，手里有一定regular alpha积累的顾问。

gold阶段只能用自己的regular alpha组合super，一个月前我用论坛的策略变换区域进行大量回测，最终总是相关性过不去，故而想利用ai进行selection和combo的表达式设计。

--------------------------------------

核心思路

Super Alpha 的质量完全取决于你选进去的组件。如果你直接把所有 alpha 等权丢进去，prod_correlation 会直接爆，提交失败。关键在于 Selection 表达式要真正筛出"多样性"，而不只是筛"好"的 alpha。

我把 Selection 分两层来写：

第一层 — 硬过滤（&& 条件）

这是入场门槛，主要过滤掉太"雷同"的 alpha：

- ! in(datacategories, 'pv') — 排除价量类 alpha，这类信号在生产库里最拥挤，是 prod_corr 超标的主要来源
- (prod_correlation < 0.30) — 单个组件 prod_corr < 0.55 根本不够，组合之后公共因子叠加，最终还是超
0.7；实测必须压到组件级别 < 0.30
- (turnover > 0.04) && (turnover < 0.25) — 换手率约束，主要是为了让 IS Ladder Sharpe 稳定通过
- (color != 'RED') — 基本卫生

第二层 — 软权重（* 之后）

对通过硬过滤的 alpha 做评分排序。我基本上固定用 (1 - prod_correlation)**2 * (1 - self_correlation) 作为起点。如果
prod_corr 反复超标，把指数升到 **3 或 **4。

Combo 表达式方面，我每次都从 combo_a(alpha, nlength=250, mode='algo1') 开始跑。我成功提交的大多数 SA 最终都是
algo1。algo2（最小相关性）在 prod_corr 边界时有帮助，但 IS Ladder Sharpe 容易不稳。如果 Ladder Sharpe
挂了，我就换多时间尺度或其他策略：

w1 = combo_a(alpha, nlength=40, mode='algo1');
w2 = combo_a(alpha, nlength=160, mode='algo1');
w3 = combo_a(alpha, nlength=252, mode='algo1');
scale(w1) + scale(w2) + scale(w3)

---

今天刚跑出来的结果

IND 区域，全部检查通过，零 FAIL：

- Region: IND | Universe: TOP500 | Neutralization: SUBINDUSTRY
- Sharpe: 3.53 | Fitness: 4.07 | Turnover: 13.19%
- IS Ladder Sharpe: 4.74 ✅
- Max Prod Correlation: 0.6154 ✅
- Max Self Correlation: 0.4964 ✅

-----------

完整工作流

---
name: WQ_BRAIN
- [code_template] `scale(w1) + scale(w2) + scale(w3)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
