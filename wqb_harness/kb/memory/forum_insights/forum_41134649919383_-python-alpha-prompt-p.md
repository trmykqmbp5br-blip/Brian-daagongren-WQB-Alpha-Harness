---
title: "[Python Alpha 挑战赛] 一句prompt一次实现prod0.71 --> prod0.69"
type: forum_insight
permalink: memory/forum_insights/forum_41134649919383_-python-alpha-prompt-p
item_id: 41134649919383
votes: 0
tags: [forum, concentrated_weight]
---

# [Python Alpha 挑战赛] 一句prompt一次实现prod0.71 --> prod0.69

## Observations
- [summary] 1, Idea：

这个 Alpha 的核心逻辑是构建一个综合
行业集中度长期历史分位（量价延伸）与基本面资金杠杆/效率因子
的双重共振模型，并且利用 AI Agent 辅助把一段极其复杂的 FastExpr 公式翻译成了极具容错性和高性能的 Python 代码。

原始因子的fast表达如下：

`ts_decay_linear(group_neutralize(rank(ts_rank(oth143_5dayrolling_industry_concentration, 252)) + rank(fnd7_ointfund_qfcnao / fnd7_ointfund_qta), subindustry), 15)`

原始python表示如下

`from brain.alphas import alpha import numpy as np import numpy.typing as npt def _clean(a): """过滤底层的极端哨兵值（Sentinel Values）及无效数据""" x = a.astype(np.float32, copy=True) x[x < -1e20] = np.nan x[~np.isfinite(x)] = np.nan return x def _rank(x): """Nan-Safe 的截面百分比排序，映射至 [0, 1]""" valid = np.isfinite(x) out = np.full(x.shape, np.nan, dtype=np.float32) if valid.sum() > 1: order = np.argsort(x[valid], kind="mergesort") ranks = np.empty(order.shape[0], dtype=np.float32) ranks[order] = np.linspace(0.0, 1.0, order.shape[0], dtype=np.float32) out[valid] = ranks return out def _ts_rank(hist): """时序百分位排名，比较最后一天在历史窗口中的大小位置""" current = hist[-1] m = np.isfinite(hist) valid_counts = np.sum(m, axis=0) valid_mask = np.isfinite(current) & (valid_counts > 1) out = np.full`
- [code_template] `ts_decay_linear(group_neutralize(rank(ts_rank(oth143_5dayrolling_industry_concentration, 252)) + rank(fnd7_ointfund_qfcnao / fnd7_ointfund_qta), subindustry)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[CONCENTRATED_WEIGHT]]
