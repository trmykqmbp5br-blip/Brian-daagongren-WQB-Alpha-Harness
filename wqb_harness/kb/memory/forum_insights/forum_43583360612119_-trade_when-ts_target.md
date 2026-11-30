---
title: "状态门控与换手约束：trade_when / ts_target_tvr 让因子更可交易"
type: forum_insight
permalink: memory/forum_insights/forum_43583360612119_-trade_when-ts_target
item_id: 43583360612119
votes: 0
tags: [forum, high_turnover, low_sharpe, concentrated_weight]
---

# 状态门控与换手约束：trade_when / ts_target_tvr 让因子更可交易

## Observations
- [summary] 状态门控与换手约束：trade_when / ts_target_tvr 让因子更可交易

很多因子 IS 回测漂亮，一进成本检查就翻车，最常见的原因不是信号方向错了，而是换手太高或权重集中在少数股票。分享一组让因子更可交易的算子组合：

用 trade_when 做状态门控

trade_when(cond, x, y) 的作用是在条件不满足时切换持仓信号。最常见的用法：

波动率门控
：rank(ts_std_dev(returns, 66)) 高的时候市场噪声大，此时切换到反向或空仓。它剪掉的是"低信噪比时期"的持仓，能同时压换手和提升稳定性。

覆盖门控
：如果某字段覆盖率在部分股票上长期为 0，用门控把这些股票从持仓里剪掉，避免它们靠填充逻辑混进组合。

用 ts_target_tvr_decay 控制换手

当 alpha 换手明显超标时，ts_target_tvr_decay 能在维持信号方向的同时把换手压到目标水平。用的时候注意：

lambda_min/lambda_max 决定衰减速度，target_tvr 设目标换手率。不要一上来就设很低的 target_tvr，先把当前换手水平跑出来，再逐档往下压，看 Sharpe 是否明显受损。

如果压换手导致 Sharpe 大幅下降，说明这个信号本身是高频的，与其硬压不如重新设计信号频率。

一个通用组合拳

`group_neutralize(trade_when(rank(ts_std_dev(returns, W)) > 阈值, alpha, -1), subindustry)`
是论坛模板里最常见的骨架：先按波动率门控剪掉噪声期，再按行业中性化去掉行业暴露，最后外层再包 scale 控制单边/双边规模。这套组合能同时处理换手、集中度、行业暴露三个提交检查项。
- [code_template] `trade_when(cond, x, y)`
- [code_template] `rank(ts_std_dev(returns, 66))`
- [code_template] `group_neutralize(trade_when(rank(ts_std_dev(returns, W)) > 阈值, alpha, -1), subindustry)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
