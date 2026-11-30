---
title: "【实战分享】HKG TOP800 + sentiment19 — 小市场情绪因子的经验心得"
type: forum_insight
permalink: memory/forum_insights/forum_41078147474199_-hkg-top800-sentiment19
item_id: 41078147474199
votes: 0
tags: [forum, general]
---

# 【实战分享】HKG TOP800 + sentiment19 — 小市场情绪因子的经验心得

## Observations
- [summary] 背景
最近一段时间专注于 HKG TOP800 区域，使用 sentiment19 dataset 摸索了一些经验，分享一下心得体会。
HKG 区域的特殊性
HKG TOP800 相比 USA TOP3000 来说，股票数量少很多，sentiment 类数据字段的 coverage 天然偏低。如果没有 coverage 处理，很多字段的有效信号会被大量空值稀释。
核心模式：ts_backfill + winsorize
通过反复试错，我总结出一个在 HKG sentiment 数据上比较有效的通用模式：
`ts_backfill(vec_avg(snt19_*), 120) + winsorize(std=4) + group_operation`

ts_backfill(120)
：HKG 市场小，很多股票不是每天都有 sentiment 数据更新，ts_backfill 用 120 天的窗口前向填充缺失值，大幅提升 coverage。5 月 22 日的公告已经确认 ts_backfill 不再计入 operator count 指标，可以放心使用。

winsorize(std=4)
：sentiment 数据偶尔有极端值（比如某只股票突然因为某个事件出现异常评分），用 4 个标准差的 winsorize 截断可以有效控制极端值的影响。

group_operation
：在 HKG TOP800 里，我主要使用 group_normalize 或 group_neutralize 来处理行业内的相对排序。

具体字段使用经验
sentiment19 dataset 有多个子字段，我试下来几个比较有信号的：

snt19_language
：vec_avg 后 group_sum 配合聚类分组效果不错

snt19_averagesentiment
：ts_quantile 分 10 组后 industry neutral

snt19_neutralcount
：vec_stddev + ts_decay_linear 平滑

snt19_positivecount
：vec_sum + group_count

snt19_averageimportance
：vec_count + abs 处理

snt19_totalcount
：vec_stddev + group_sum

核心公式参考：
`group_sum(winsorize(ts_backfill(vec_avg(snt19_language), 120), std=4), densify(cluster_group))

group_neutralize(ts_quantile(winsorize(ts_backfill(vec_avg(snt19_averagesentiment), 120), std=4), 10), densify(sector))

group_neutralize(ts_decay_linear(winsorize(ts_backfill(vec_stddev(snt19_neutralcount), 120), std=4), 3), densify(sector))`
设置建议

Region: HKG / Universe: TOP800 / Delay: 1 / Decay: 3

Neutralization: FAST（配合 group_neutralize / regression_neut）

Test Period: P1Y（小市场 OS 波动大，1 年窗口较稳定）

匹配 Pyramid: HKG/D1/SENTIMENT（multiplier 1.7）

ts_backfill 免费提醒
5 月 22
- [code_template] `ts_backfill(vec_avg(snt19_*), 120) + winsorize(std=4)`
- [code_template] `ts_backfill(120)`
- [code_template] `winsorize(std=4)`
- [code_template] `group_sum(winsorize(ts_backfill(vec_avg(snt19_language), 120), std=4), densify(cluster_group))`
- [code_template] `group_neutralize(ts_quantile(winsorize(ts_backfill(vec_avg(snt19_averagesentiment), 120), std=4), 10), densify(sector))`
- [code_template] `group_neutralize(ts_decay_linear(winsorize(ts_backfill(vec_stddev(snt19_neutralcount), 120), std=4), 3), densify(sector))`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
