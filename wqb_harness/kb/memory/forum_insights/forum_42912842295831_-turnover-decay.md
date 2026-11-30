---
title: "【系统方法】降 Turnover 不只是调 decay——按'信号代价'排序的完整工具箱"
type: forum_insight
permalink: memory/forum_insights/forum_42912842295831_-turnover-decay
item_id: 42912842295831
votes: 0
tags: [forum, high_turnover, low_sharpe]
---

# 【系统方法】降 Turnover 不只是调 decay——按"信号代价"排序的完整工具箱

## Observations
- [summary] 降 Turnover 是新手最容易走进死胡同的操作。很多人一看到 Turnover 超标，就把 decay 调到 20、30，结果 Turnover 是降了，Sharpe 也一起崩了。其实降 Turnover 有很多手段，关键在于
按"对信号质量的代价"从低到高排序
来尝试。

第一梯队：几乎不损伤信号

1.
decay 小步上调（0→5→8）
：decay 的本质是"把今天的信号和前几天的信号加权平均"，小幅上调对信号方向的损伤很小，但能显著平滑日间抖动。这是最便宜的第一步。

2.
hump(signal, 0.01)
：这是被严重低估的降换手工具。它只在信号变化超过阈值时才调整仓位，微小的漂移被忽略，真实的信号切换被保留。相比 decay 的"整体抹平"，hump 能保持信号的形状。

第二梯队：轻微损伤，可接受

3.
ts_decay_linear 替代 ts_mean
：在表达式内部做时间加权，比纯 ts_mean 对近期信号更敏感，同时又能平滑。

4.
拉长 lookback 窗口
：ts_rank(x, 250) 比 ts_rank(x, 20) 换手低得多，但代价是信号对近期市场变化迟钝。适合基本面/长周期信号，不适合高频信号。

第三梯队：会改变信号结构，谨慎使用

5.
trade_when(condition, signal, -1)
：只在条件触发时更
- [code_template] `hump(signal, 0.01)`
- [code_template] `ts_rank(x, 250) 比 ts_rank(x, 20)`
- [code_template] `trade_when(condition, signal, -1)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
