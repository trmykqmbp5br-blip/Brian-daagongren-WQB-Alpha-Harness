---
title: "【Alpha Idea】高管净买入强度在 AMR 市场的因子化尝试"
type: forum_insight
permalink: memory/forum_insights/forum_43217947413143_-alpha-idea-amr
item_id: 43217947413143
votes: 0
tags: [forum, high_turnover, low_fitness, low_sharpe, concentrated_weight]
---

# 【Alpha Idea】高管净买入强度在 AMR 市场的因子化尝试

## Observations
- [summary] 数据集：insider_agg_matrix（ATOM）｜市场：AMR / TOP600 / D1｜金字塔：AMR/D1/INSIDERS ×1.4
推荐结果：Sharpe 1.76，Fitness 1.27，Ret/DD 2.15｜15 轮回测

——————————
核心 Idea
——————————

【灵感从哪来】
不是从零挖塔，而是从一条已有 ATOM 票的「能跑但交不出去」出发。起始版本用高管二级市场买入股数的「40 日标准差 / 40 日区间」，想区分持续买入和一次性尖峰；回测上两年 Sharpe 2.08 不差，但集中度 50.8%、多空只有 49/74，Sharpe 1.31、Fitness 1.19 卡在 warning 线下面。优化过程中又读了 Cohen 等（2012）关于机会主义内部人、Lakonishok & Lee（2001）和 Jeng 等（2003）关于「买入比卖出更有信息、信息在披露后缓慢进价格」的经典结论，和论坛里关于稀疏内部人数据导致 CONCENTRATED_WEIGHT 的讨论——这些一起把方向从「买入波动形态」拧到「净买入强度」。

【为什么可能带来超额收益】
内部人尤其是高管，在二级市场用自有资金买入，往往带着对公司前景的私有判断；卖出则常混有行权、流动性、分散持股，信息含量弱得多。如果市场短期只反应了「有没有交易」的尖峰，而没有充分定价「这段时间净买入有多强、买入是否仍新鲜」，横截面上「净买入强度高 + 近端仍有买入脉冲」的股票，后续应有正向超额。这不是赌「昨天刚披露就涨」的日内博弈，而是赌机会主义买入的方向和持续性在季度尺度上还没被完全套利掉。

【刻意不做什么】
不做 levels（谁买得多就做多）；不把卖出当对称主信号；不用「波动/区间」去量稀疏事件——那会把仓位堆在刚发生过交易的少数股票上。

——————————
数据处理
——————————

Dataset：insider_agg_matrix（Smart Insider Transaction Aggregates），全程 ATOM，不混价量或基本面。金字塔 AMR/D1/INSIDERS ×1.4。

关键字段：
• total_secondary_top_buy_shares — 高管本人二级市场直买股数合计（MATRIX；覆盖约 68%，alphaCount≈3）
• total_secondary_top_sell_shares — 高管本人二级市场直卖股数合计（同上；卖出只做减项）

两个字段都是事件型：有披露/交易的日子才非零。68% 覆盖是「历史上出现过值」，不是每天都有新交易。

处理链路：
1. 回填（ts_backfill，约 20 日）：扩覆盖，救集中度。
2. 慢窗口均值（约 66 日）：买卖分别收成季度强度，买减卖得慢速净买入。
3. 快窗口买入（约 40 日）：只放买入腿，补近端脉冲；单独做主信号 Sharpe 一般，两年很好，故作第二腿。
4. 截面化：两路各自 rank 后相加。
5. 风险包装：normalize(useStd=true, limit≈0.75) + STATISTICAL 中性化。
6. 可选凸性：signed_power(..., 2) 只多约 0.02 Sharpe，可删。

没采用的清洗：在原 std/range 上直接套 backfill 会毁 Sharpe；长窗 ts_zscore 会误读「没交易」；ts_decay_linear 替均值会让换手翻倍。

——————————
实现方式
——————————

因子构造逻辑：
• 主腿（慢）：直买、直卖回填 → 季度均值 → 相减 → 可选凸化 → rank
• 副腿（快）：买入回填 → 更短均值（约 40 日）→ rank
• 合成：两路 rank 相加 → normalize 限幅

关键 Operator：ts_backfill（扩覆盖）｜ts_mean（收成强度）｜subtract（净买入）｜rank + add（双尺度合成）｜normalize（压集中度）

Setting：AMR / TOP600 / D1｜STATISTICAL｜decay=0｜trunc=0.08｜pasteurization=ON｜nanHandling=ON
（分组中性化 SUBINDUSTR
- [code_template] `signed_power(..., 2)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
