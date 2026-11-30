---
title: "模板硬跑 #2：Profit-to-Size / 盈余差 / 预期质量 / 情绪差 / 期权IV"
type: forum_insight
permalink: memory/forum_insights/forum_43778747993239_-2-profit-to-size
item_id: 43778747993239
votes: 0
tags: [forum, low_fitness, low_sharpe, low_margin]
---

# 模板硬跑 #2：Profit-to-Size / 盈余差 / 预期质量 / 情绪差 / 期权IV

## Observations
- [summary] #1 那批用完了，这期换另外 5 个硬跑。还是 USA/TOP3000/INDUSTRY（除非另注），预期写在前头，结果写实测。

1. Profit-to-Size 时序
（YW42946）
骨架：
`ts_op(group_rank(profit)/ (group_rank(size)+1), days)`
落地：
`ts_delta(group_rank(sales, industry)/(group_rank(cap, industry)+1), 66)`
预期：基本面动量，方向大概正，Sharpe 中等就行；cap 大概率 overused。
结果：alpha
`XgbvZ9Qm`
，Sharpe 0.35 / Fit 0.13 / TO 7.9%。挂 LOW_SHARPE / FITNESS / LADDER。确实有 overused cap 警告。
吐槽：方向对了但强度不够。66 天 delta 可能太钝，下次试 ts_rank 或者换 profit 腿（EBIT/NI）。

2. 估计 vs 实际盈余差
（YW42946 estimate/actual）
原式：
`group_zscore(group_zscore(act)-group_zscore(est), industry)`
落地：act=
`act_q_ebi_value`
，est=
`est_q_ebi_mean`
（同库 analyst7）。
预期：故事正统，三重 zscore 容易把信号洗没；覆盖偏季频。
结果：
`QPbNRoXX`
Sharpe -0.13 / Fit -0.02，SubU/2Y 都挂。
吐槽：负的。可能该取负号（超预期反转），或者 act/est 量纲不对——一个是实际 EBIT、一个是前瞻均值，时间对齐有坑。

3. 预期质量门槛
（JS30938 中文模板）
原帖照抄：
`if_else(greater(act_q_bps_surprisenum, 5), ts_scale(act_q_ebi_surprisestd, 60), 0)`
预期：人数门槛砍覆盖；用 surprise
std
当信号，方向我其实没想通——离散度高到底是好是坏？
结果：
`0mXNVqmp`
Sharpe 0.14，2Y -0.57。TO 倒是低（4.9%）。
吐槽：门槛有了，信号腿选 std 偏怪。下次换成 surprisemean，或者门槛改用 ebi_surprisenum 对齐同一指标。

4. 正负情绪时序差
（YW42946 Sentiment Comparison）
骨架：
`ts_op(rank(backfill(pos))-rank(backfill(neg)), days)`
落地 sentiment23：
`ts_mean(rank(ts_backfill(snt23_4pos_mean_113,20))-rank(ts_backfill(snt23_4neg_mean_111,20)), 60)`
预期：覆盖一般，TO 可能高；至少不该 ERROR。
结果：
`3qXkK3YZ`
Sharpe 0.21 / Fit 0.06 / TO 5.9%，挂 Sharpe/Fit/2Y。
吐槽：正一点点，但离提交远。字段后缀 _113/_111 是同系列配对，算对上了；强度不够可能是窗太长或者需要 industry 中性外再套一层。

5. 期权 Put−Call IV 差
（YW42946 option Greeks）
原帖是 put_greek−call_greek；我这边没顺手找到 MATRIX delta 腿，改用 option8 的 IV：
`group_zscore(implied_volatility_put_20 - implied_volatility_call_20, industry)`
预期：覆盖窄，TO 可能飙。
结果：
`mLm0G0Q5</`
- [code_template] `ts_op(group_rank(profit)/ (group_rank(size)+1), days)`
- [code_template] `ts_delta(group_rank(sales, industry)/(group_rank(cap, industry)+1), 66)`
- [code_template] `group_zscore(group_zscore(act)-group_zscore(est), industry)`
- [code_template] `if_else(greater(act_q_bps_surprisenum, 5), ts_scale(act_q_ebi_surprisestd, 60), 0)`
- [code_template] `ts_op(rank(backfill(pos))-rank(backfill(neg)), days)`
- [code_template] `ts_mean(rank(ts_backfill(snt23_4pos_mean_113,20))-rank(ts_backfill(snt23_4neg_mean_111,20)), 60)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[LOW_FITNESS]]
