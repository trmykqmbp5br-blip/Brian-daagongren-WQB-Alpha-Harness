---
title: "【Alpha 模板】USA 点亮 imbalance Pyramid"
type: forum_insight
permalink: memory/forum_insights/forum_35137118557079_-alpha-usa-imbalance-pyram
item_id: 35137118557079
votes: 0
tags: [forum, general]
---

# 【Alpha 模板】USA 点亮 imbalance Pyramid

## Observations
- [summary] Alpha Template

Alpha模版之逆向失衡熵值挖掘（微观结构异常检测）：用反转信息熵量化失衡模式复杂性，捕获市场微观结构异常信号

`reverse(ts_entropy({field}, 144))`

一、构造逻辑（公式拆解）

内层
：
`ts_entropy(imb5_score, 144)`
→ 过去144天的失衡评分信息熵
外层
：
`reverse(x)`
→ 时间序列反转操作

内层
：这只股票过去144天里，5分钟失衡评分的"随机性"有多强。
外层
：对熵值序列进行时间反转，将最新的不确定性信号映射到历史位置。

因子
："失衡复杂性的时间反射" = 通过反转操作捕获失衡模式的异常变化，即经过时间反转的微观结构质量信号。

二、金融直觉（经济学含义）

低值
：失衡模式高度规律，市场微观结构稳定 ⇒ 流动性充足，价格发现效率高，信号较弱。
高值
：失衡模式极度复杂，微观结构混乱 ⇒ 流动性枯竭或异常交易，蕴含强烈的反转信号。

本质
：基于市场微观结构理论，把"订单失衡的复杂性"当成流动性压力度量，把"时间反转"当成异常检测器，追求微观结构金融学中的流动性异常识别。

三、使用场景（交易层面）

微观结构异常策略
：因子极端高 → 做空（流动性枯竭反转）；极端低 → 做多（稳定上涨），配合行业/市值中性化降低系统性风险。

流动性过滤
：在构建其他因子前，先剔除失衡熵值过高的股票，避免"流动性陷阱"影响模型稳定性。

风险控制
：把该因子作为流动性风险调节系数，与其他alpha因子相乘，在流动性异常时降低仓位。

四、应用举例

`group_normalize(-ts_min_max_diff(-reverse(ts_entropy(imb5_mktcap, 144)), 66), densify(sector))`

构造逻辑分解
：

最内层
：
`reverse(ts_entropy(imb5_mktcap, 144))`
→ 市值加权失衡熵值反转

中间层
：
`-ts_min_max_diff(-x, 66)`
&nbs
- [code_template] `ts_entropy({field}, 144))`
- [code_template] `ts_entropy(imb5_score, 144)`
- [code_template] `group_normalize(-ts_min_max_diff(-reverse(ts_entropy(imb5_mktcap, 144)), 66), densify(sector))`
- [code_template] `ts_entropy(imb5_mktcap, 144))`
- [code_template] `ts_min_max_diff(-x, 66)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
