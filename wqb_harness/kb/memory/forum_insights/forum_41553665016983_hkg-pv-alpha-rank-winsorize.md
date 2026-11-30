---
title: "HKG PV Alpha 优化心得：rank(winsorize)+ts_quantile+decay=0 三重组合拳"
type: forum_insight
permalink: memory/forum_insights/forum_41553665016983_hkg-pv-alpha-rank-winsorize
item_id: 41553665016983
votes: 0
tags: [forum, high_turnover, low_fitness, low_sharpe, low_2y_sharpe]
---

# HKG PV Alpha 优化心得：rank(winsorize)+ts_quantile+decay=0 三重组合拳

## Observations
- [summary] HKG PV Alpha 优化心得：rank(winsorize) + ts_quantile + decay=0 三重组合拳

背景

最近在 HKG TOP800 上优化了一系列纯 PV alpha，发现在量价信号上有一个非常稳定且可复现的优化模式。分享出来供大家参考。

核心模式

`# 通用模板
signal=(volume - adv20) / adv20; # 1. 原始量价信号
signal_e=rank(winsorize(signal, std=0.5)); # 2. rank前置 + 极紧winsorize
alpha=ts_quantile(signal_e, 252); # 3. 长窗口分布变换
alpha_e=signed_power(alpha, 0.5); # 4. 压缩信号
hump(alpha_e, hump=0.0016) # 5. 大hump控换手`

实测数据（HKG TOP800, maxTrade=ON）

指标

原始表达式

优化后

提升

Sharpe

1.72

1.78

+0.06

Fitness

1.15

1.03

✅达标

2Y Sharpe

0.96

1.79

+0.83

SUB_S

1.01

1.09

+0.08

原始:
`signed_power(ts_quantile((volume-adv20)/adv20, 126), 1.5)`
, decay=5, SECTOR
最终: 上面模板, decay=1, INDUSTRY

为什么有效

1. rank(winsorize(std=0.5)) 前置是最关键一步

rank 把截面分布抹平 → 再送 ts_quantile 做时序分布变换 → 信号稳定性质变。winsorize std=0.5 极端紧截尾去掉异常量比。这一步 Claude AI 在 4 轮优化中完全没意识到，困在 decay trade-off 里出不来。

2. decay=0~1 对 PV 信号是硬要求

decay=5 → 2Y 0.96 直接挂。decay=0 → 2Y 瞬间提到 1.73。任何正 decay 都会严重伤害 HKG 量价信号的时序稳定性。EUR 权重信号也有同样规律：decay=5→Sh 1.28，decay=0→Sh 1.74。

3. hump 可以很大

0.0016 远超常见的 0.0001-0.0005。因为 rank 前置已经把分布均匀化了，大 hump 不会过度压制信号，反而精准控制换手率（28.8%）。

同样模式在 EUR 权重信号上的验证

`signal=ts_backfill(w1 * w2, 252);
signal_w=winsorize(signal, std=0.75);
signal_e=-ts_quantile(signal_w, 756);
alpha=signed_power(signal_e, 0.5);
hump(alpha, hump=0.0003)`

EUR TOP2500: Sh 1.28→1.74, Fit 0.64→1.02, 2Y 1.37→2.33。decay=0 + winsorize(0.75) + sp(0.5) 的配方在不同数据集和区域上都复现成功。

关键教训

不要跳过参数值
：deca
- [code_template] `rank(winsorize)`
- [code_template] `rank(winsorize(signal, std=0.5))`
- [code_template] `ts_quantile(signal_e, 252)`
- [code_template] `signed_power(alpha, 0.5)`
- [code_template] `hump(alpha_e, hump=0.0016)`
- [code_template] `signed_power(ts_quantile((volume-adv20)/adv20, 126), 1.5)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
