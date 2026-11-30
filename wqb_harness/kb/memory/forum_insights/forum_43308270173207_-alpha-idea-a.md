---
title: "【Alpha Idea】当'价值因子'在 A 股深度失效时——一次定价体制探测与成长溢价因子的诞生"
type: forum_insight
permalink: memory/forum_insights/forum_43308270173207_-alpha-idea-a
item_id: 43308270173207
votes: 0
tags: [forum, high_turnover, low_sharpe]
---

# 【Alpha Idea】当"价值因子"在 A 股深度失效时——一次定价体制探测与成长溢价因子的诞生

## Observations
- [summary] 一、核心 Idea

灵感起点是中文论坛一篇《【Alpha灵感】估值因子》帖：BP（净资产/市值）配合 ts_rank 与 group_neutralize 在其他区域表现良好。

我的第一反应是"把 BP 搬到 CHN 试试"。但真正有价值的是接下来发生的事——
我没有直接接受"价值因子应该为正"的先验，而是把实测结果当成了一次"市场定价体制探测"
：

用 model175 的
`mdl175_bp`
（净资产/总市值，coverage 1.0）在 CHN TOP2000U D1 上跑了 8 个变体（原始排名、ts_rank 120/250、市值分桶、与 ROA/股息组合等），结果
全部深度负值（Sharpe -0.94 ~ -2.42），且换手率极低（2.5%-13%）、全族方向完全一致

这个"整齐的负号"本身就是一个强信号。它说明 CHN 市场在系统性给
低账面市值比（高估值、成长属性强）的股票支付溢价
——即"成长溢价"。这不是某个数据集的噪声，而是市场定价体制：

后续 4 组独立实验与之闭环：model175 应计质量（acca）为正但微弱、model36 低违约风险因子为负（-0.3~-0.5）、ROA 对市值回归的特质盈利不定价（-0.02）、而远期盈利收益率 E/P（sbipe）为正（0.87）。
CHN 市场区分了"账面价值"与"预期盈利"：前者被忽略，后者被定价。

文献佐证：A 股散户交易占比高、题材/成长风格轮动主导，价值因子长期失效是卖方研报反复记载的现象。

为什么这个逻辑可能带来超额收益
：低 B/P 股票对应高估值成长股，散户市场的注意力与资金流系统性偏向"故事"，使成长股的估值溢价持续存在且未被套利消除。做多低 B/P、做空高 B/P，等价于做一个"市场风格偏好的做市商"。

二、数据处理

数据集
：model175（China Fundamentals and Technicals Model），关键字段
`mdl175_bp`
（B/P，覆盖率 1.0，point-in-time）。

清洗与对齐
：仅用
`ts_backfill(x, 20)`
处理财报披露空窗与个股停牌导致的缺失——20 日窗口是权衡：太短覆盖不足，太长引入陈旧信息。

没有做的
：未做额外的去极值（rank 类算子天然免疫极端值）、未做行业内标准化（settings 面板的 SUBINDUSTRY 中性化承担了这一步）。

对比过的变换
：原始值、ts_rank(120)、ts_rank(250)、ts_delta(60)（BP 动量）——原始值与 ts_rank 版本信号强度接近，ts_rank 250 版本更弱，最终选原始值排名（算子最少、可解释性最强）。

三、实现方式

**最终表达式

`signal = group_rank(`
- [code_template] `ts_backfill(x, 20)`
- [code_template] `ts_rank(120)、ts_rank(250)、ts_delta(60)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
