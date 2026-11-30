---
title: "ASI MINVOL1M市场Robust Universe优化案例"
type: forum_insight
permalink: memory/forum_insights/forum_37473718017175_asi-minvol1m-robust-universe
item_id: 37473718017175
votes: 0
tags: [forum, low_sharpe, low_robust_universe_sharpe]
---

# ASI MINVOL1M市场Robust Universe优化案例

## Observations
- [summary] 在ASI MINVOL1M市场（亚太地区除日本，最小波动率前1000只股票）的优化实践中，我们通过系统性的方法解决了Robust Universe Sharpe和Returns不达标的问题，成功将Alpha 优化至12项检查全部通过。

问题分析
原始Alpha 在Robust Universe测试中失败：
- Robust Universe Sharpe**: 2.78 < 2.88（阈值）
- Robust Universe Returns**: 0.0604 < 0.0624（阈值）
- 日本市场Sharpe**: 1.12（达标但偏低）

核心优化策略

1. 释放信号上限（异常值管理）
- 问题：过度压缩异常值（winsorize std=4）削弱了日本市场的有效信号
- 解决方案：放宽winsorize阈值至std=5，保留更多极端信号
- 效果：日本市场Sharpe从1.12提升至1.34，提供安全垫

2. 外科手术式去噪（流动性过滤）
- 问题：低流动性股票（成交量尾部3%）贡献噪音但无实际交易价值
- 解决方案：使用乘法过滤 `(group_rank(ts_mean(volume, 20), country) > 0.03) * alpha`
- 效果：剔除尾部噪音，降低Main Sharpe分母，助攻Robust Universe通过

3. 精妙的比率控制
- 机制：通过控制Main Sharpe（3.28）来确保Robust Universe达标
- 计算：Robust Threshold = 3.28 × 0.9 = 2.95，实际Robust Sharpe = 3.04
- 策略：使用成交量过滤防止Main Sharpe过度膨胀，保持合理比率

4. 细粒度分组中性化
- 分组结构：`group_cartesian_product(country, densify(bucket(rank(cap), range='0, 1, 0.1')))`
- 优势：同时锁定国家和市值十分位，创造更公平的竞争环境
- 效果：日本大票只与日本大票比较，消除跨国市值偏差

5. 时序参数优化
- 衰减窗口：`ts_decay_linear(..., 5)` 替代原始decay=1
- 排名窗口：`ts_rank(..., 30)` 保持信号时效性
- 回填窗口：`ts_backfill(..., 60)` 确保数据连续性

最终优化表达式：
scale((group_rank(ts_mean(volume, 20), country) > 0.03) *
group_neutralize(
group_rank(
ts_rank(
ts_decay_linear(
ts_backfill(winsorize(star_eps_surprise_prediction_fy1, std=5), 60),
5
),
&nbsp
- [code_template] `group_rank(ts_mean(volume, 20), country) > 0.03)`
- [code_template] `group_cartesian_product(country, densify(bucket(rank(cap), range='0, 1, 0.1')))`
- [code_template] `ts_decay_linear(..., 5)`
- [code_template] `ts_rank(..., 30)`
- [code_template] `ts_backfill(..., 60)`
- [code_template] `scale((group_rank(ts_mean(volume, 20), country) > 0.03)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[LOW_SHARPE]]
