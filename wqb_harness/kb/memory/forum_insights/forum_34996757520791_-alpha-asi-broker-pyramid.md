---
title: "【Alpha 模板】ASI 点亮 broker Pyramid"
type: forum_insight
permalink: memory/forum_insights/forum_34996757520791_-alpha-asi-broker-pyramid
item_id: 34996757520791
votes: 0
tags: [forum, general]
---

# 【Alpha 模板】ASI 点亮 broker Pyramid

## Observations
- [summary] Alpha Template

Alpha模版之信念熵值幂放大（行为金融预测质量）：用信息熵量化预测不确定性，幂函数放大强信号

`signed_power(ts_entropy({field}, 144), 0.618)`

一、构造逻辑（公式拆解）

分子：ts_entropy({field}, 144)
→ 过去 144 天的信念强度信息熵
外层：signed_power(x, 0.618)
→ 黄金比例幂次变换

分子
：这只股票过去 144 天里，Minkabu用户预测的信念强度有多"随机"。
外层
：对信息熵进行非线性幂变换，放大强信号、压制弱信号。

因子
："信念不确定性 ^ 0.618" = 保持符号的非线性强化，即经过黄金比例调优的预测质量信号。

二、金融直觉（经济学含义）

低值
：信念强度变化规律性强，预测行为稳定 ⇒ 群体意见相对一致，信号较弱。
高值
：信念强度高度随机波动，预测行为不稳定 ⇒ 市场分歧巨大，蕴含强烈信号。

本质
：基于信息论的思想，把"预测行为的随机性"当成不确定性度量，把"非线性幂变换"当成信号增强器，追求行为金融学中的预测质量评估。

三、使用场景（交易层面）

行为分歧策略
：因子极端高 → 做多；极端低 → 做空，配合 行业/规模中性化 降低系统性风险。

预测质量过滤
：在对其他broker因子打分前，先剔除信念熵值过低的股票，避免"低分歧陷阱"。

组合加权
：把该因子作为 预测质量调节系数，与其他 alpha 因子相乘，提升信息比率。
- [code_template] `signed_power(ts_entropy({field}, 144), 0.618)`
- [code_template] `ts_entropy({field}, 144)`
- [code_template] `signed_power(x, 0.618)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
