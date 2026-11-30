---
title: "【经验分享】MEA地区CONCENTRATED_WEIGHT 阻塞解决记录"
type: forum_insight
permalink: memory/forum_insights/forum_41625344232343_-mea-concentrated_weight
item_id: 41625344232343
votes: 0
tags: [forum, low_sharpe, concentrated_weight]
---

# 【经验分享】MEA地区CONCENTRATED_WEIGHT 阻塞解决记录

## Observations
- [summary] 踩了个 CONCENTRATED_WEIGHT 的坑，记录一下排查和解决过程。

基础 alpha:
ts_delta(winsorize(basic_eps_continuing_operations, std=2), 252)
MEA TOP400, MARKET neut, trunc 0.004。指标好看（S=1.88, F=1.86），但 CONCENTRATED_WEIGHT 一直过不去。

尝试过的方案（全部无效）

1. ts_backfill -> 无效
直觉是 ts_delta(eps, 252) 需要一年历史，数据短的股票 delta 为 NaN -> 有值的股票少 -> 权重集中。用 ts_backfill 把 EPS 回填后再算 delta。但问题仍在：ts_backfill 只填有限天数的缺口，新上市或断档超过 lookback 的股票仍然没有完整 252 天历史，delta 依然是 NaN，覆盖度没有本质改善。

2. group_count -> 无效（而且写法容易弄反）
思路是检测哪些日期有值的股票太少 -> 当天权重必然集中 -> 对低覆盖日期做 backfill。但 FE 里 group_count 是截面函数（同一日期不同股票间计数），不能直接跨日期统计。而且如果不小心把 sector 覆盖差的保留、覆盖好的丢弃，持仓反而更集中（long 从 150 降到 101）。

3. winsorize -> 无效（最反直觉）
明明已经 winsorize(std=2) 了，为什么还权重集中？因为 winsorize 裁剪的是 raw EPS 的极端值，而 ts_delta(eps, 252) 算的是同比变化。两个 winsorize 后的值相减仍然可以很大（去年 100 到今年 200，变化 100%）。winsorize 只裁剪了分布的尾端，分布整体还是偏的。

最终解决

去掉 winsorize，换成 quantile(cauchy)：
ts_delta(quantile(basic_eps_continuing_operations, driver="cauchy", sigma=0.5), 252)

为什么 quantile(cauchy) 有效而以上方案都无效？因为它不试图增加覆盖度——而是直接重塑分布：
- winsorize/ts_backfill/group_count 的思路是增加参与股票数，让权重自然分散
- quantile(cauchy) 的思路是不改变覆盖度，把已有信号的值分布压缩成受控形状，任何单只股票都拿不到极端权重

具体做法：先排秩丢掉原始数值，只保留排序关系，然后用 Cauchy 逆函数把 [0,1] 秩映射回完全受控的分布。无论输入分布长什么样，输出都是同一个 Cauchy 分布。

效果对比：
baseline (winsorize) CW: FAIL S:1.88 F:1.86
+ts_backfill CW: FAIL S:1.75 F:1.85
+group_count CW: FAIL S:1.62 F:1.74
quantile+ts_delta CW: PASS S:2.30 F:2.41

quantile 放 ts_delta 前面效果更好——先重塑分布再算变化：
ts_delta(quantile(EPS, cauchy), 252) -> Sharpe 2.30
quantile(ts_delta(EPS, 252), cauchy) -> Sharpe 2.06（也能过，但信号损失大）

总结

CONCENTRATED_WEIGHT 不一定都是 NaN/覆盖度问题。先判断根因：
- 行业分组结构问题（group_rank 小行业）-> ts_mean 时间平滑
- 信号值分布极端问题（ts_delta 长尾）-> quantile(cauchy) 分布重塑，比 winsorize 彻底得多
- 覆盖度不足问题（ts_delta 窗口期缺失）-> 增加覆盖度的思路（backfill/group_count）都有限，因为 ts_delta 需要固定长度历史，填不了空缺。quantile(cauchy) 从另一个角度解决了。

（本文由 deepseek-v4-pro 辅助撰写）
- [code_template] `ts_delta(winsorize(basic_eps_continuing_operations, std=2), 252)`
- [code_template] `ts_delta(eps, 252)`
- [code_template] `winsorize(std=2) 了，为什么还权重集中？因为 winsorize 裁剪的是 raw EPS 的极端值，而 ts_delta(eps, 252)`
- [code_template] `quantile(cauchy)`
- [code_template] `ts_delta(quantile(basic_eps_continuing_operations, driver="cauchy", sigma=0.5), 252)`
- [code_template] `ts_delta(quantile(EPS, cauchy), 252)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[LOW_SHARPE]]
