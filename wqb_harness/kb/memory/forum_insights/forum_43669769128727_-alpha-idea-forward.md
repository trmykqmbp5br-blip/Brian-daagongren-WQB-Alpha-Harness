---
title: "【Alpha Idea】预期市盈率的'冷门价值'：Forward PE 单字段低频骨架在 JPN 市场的因子化尝试"
type: forum_insight
permalink: memory/forum_insights/forum_43669769128727_-alpha-idea-forward
item_id: 43669769128727
votes: 0
tags: [forum, high_turnover, concentrated_weight, self_correlation, low_margin]
---

# 【Alpha Idea】预期市盈率的"冷门价值"：Forward PE 单字段低频骨架在 JPN 市场的因子化尝试

## Observations
- [summary] TL;DR
：在几乎全员卷量价与情绪的 JPN 市场，用一个人人可查却少人问津的估值字段——fundamental30 的 Price to Forecasted Earnings（userCount 仅 10）——构建了单假设、单路径的低频价值骨架。两个变体均已通过平台 IS 测试并提交：S 2.10 / F 1.86 / Margin 27bp / TO 7.2%，以及 S 2.04 / F 1.68 / Margin 31bp / TO 5.5%。本文按征文要求拆解 idea、数据处理、实现、模板与踩坑。

💡 一、核心 Idea

灵感来源
：一次对 JPN 数据集的"冷门度扫描"。在按 userCount / alphaCount 排序 Fundamental 类字段时，发现 fundamental30（Japan fundamental data by sectors）里躺着一个
`fnd30_679cr`
（Price to Forecasted Earnings，预期市盈率），覆盖 JPN TOP1600 一半的股票，但 userCount 只有 10、alphaCount 只有 17——在 JPN 这个反转与动量严重内卷的市场，前瞻估值口径几乎无人问津。

经济逻辑
：预期市盈率 = 价格 ÷ 预测 EPS。相比静态 trailing PE，forward 口径的
- [code_template] `ts_backfill(x, 132)`
- [code_template] `hump(group_zscore(-ts_backfill(vec_avg(fnd30_679cr),132),industry),hump=0.0005)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
