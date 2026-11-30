---
title: "Python alpha 里 np.nan_to_num 填 0 是在造伪信号：缺失值这么补才不坑"
type: forum_insight
permalink: memory/forum_insights/forum_41995684431767_python-alpha-np-nan_to_num-0
item_id: 41995684431767
votes: 0
tags: [forum, low_sub_universe_sharpe]
---

# Python alpha 里 np.nan_to_num 填 0 是在造伪信号：缺失值这么补才不坑

## Observations
- [summary] 看论坛里有人用蒙特卡洛/GBM 跑 python alpha，代码里
`np.nan_to_num`
把缺失填 0 防崩溃——这步我踩过，填 0 其实是在
制造伪信号
，尤其覆盖低的 region。

坑一：填 0 不是补洞，是造假。
IND/TOP3000/D1 下很多字段覆盖才 ~40%，缺失不是随机是系统性（财报季/停牌）。
`nan_to_num(0)`
把"无数据"变成"值为0"，rank 时这些票被当成真实最低分，信号退化成只在有数据票上成立。我用
`ts_backfill(days=N)`
按可得日对齐更干净。

坑二：事件窗口被抹平。
earnings/fundamental 季度更新，D1 下是"昨天盘后"，
`nan_to_num`
在事件日把跳变填平，假信号喂出来。这种字段先
`ts_backfill`
隔离事件再算。

坑三：Full Universe 漂亮 ≠ Sub-Universe 过关。
GLB 高频在 APAC/EMEA 覆盖骤降到 5-10%，Full S 1.5 但 Sub FAIL——根因是覆盖率陷阱不是参数。先
`get_datafields`
查各 region coverage 再定 universe，进信号先
`group_rank`
/
`zscore`
别拿原始分当权重。

祝大家 vf 早日 1.0（笑
- [code_template] `ts_backfill(days=N)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[LOW_SUB_UNIVERSE_SHARPE]]
