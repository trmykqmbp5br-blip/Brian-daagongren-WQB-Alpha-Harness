---
title: "【Alpha 模版】在CHN中点亮fundamental"
type: forum_insight
permalink: memory/forum_insights/forum_34511703253015_-alpha-chn-fundamental
item_id: 34511703253015
votes: 0
tags: [forum, low_sharpe, self_correlation]
---

# 【Alpha 模版】在CHN中点亮fundamental

## Observations
- [summary] Alpha模版之波动率调整Z-score（风险调整估值）：用短期波动率去调整长期估值偏离

divide(ts_zscore({fundamental}, 500), ts_std_dev(ts_zscore({fundamental}, 63), 252))

一、构造逻辑（公式拆解）

`分子：ts_zscore(a, 500)               → 过去 500 天的估值偏离度 分母：ts_std_dev(ts_zscore(a, 63), 252) → 最近 252 天里，63 天估值偏离度的“波动率”`

分子：这只股票现在相对于它自己 两年窗口的均值 是贵还是便宜。
分母：最近一年里，这只股票 63 天的偏离度本身有多“抖”。
因子：“偏离度 ÷ 偏离度的波动率” = 单位风险下的偏离幅度，即风险调整后的估值信号。

二、金融直觉（经济学含义）

低值：当前估值偏离不大，或者偏离虽大但“波动率”极高 ⇒ 信号弱，不值得博弈。

高值：估值显著便宜/贵，且这种偏离 在历史上很稳定 ⇒ 信号强，大概率出现均值回归。

本质：Sharpe 式的思想，把“估值偏离”当成收益，把“估值波动”当成风险，追求 单位风险的最大偏离。

三、使用场景（交易层面）

均值回归：因子极端高 → 做多；极端低 → 做空，配合 行业/市值中性化 降低系统性风险。

风控过滤：在对估值因子打分前，先剔除分母（波动率）过高的股票，避免“高波动陷阱”。

组合加权：把该因子作为 风险调整系数，与其他 alpha 因子相乘，提升信息比率。

四、应用举例

1. fnd5（已提交）

2. fnd6（已提交）

3. fnd27（ppac相关性高了，没提交的了）
- [code_template] `ts_zscore({fundamental}, 500), ts_std_dev(ts_zscore({fundamental}, 63), 252))`
- [code_template] `ts_zscore(a, 500) → 过去 500 天的估值偏离度 分母：ts_std_dev(ts_zscore(a, 63), 252)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[LOW_SHARPE]]
