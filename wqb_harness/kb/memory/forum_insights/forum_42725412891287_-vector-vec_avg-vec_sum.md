---
title: "【VECTOR 字段解锁】vec_avg / vec_sum / vec_max / vec_count 四个聚合算子实测可用"
type: forum_insight
permalink: memory/forum_insights/forum_42725412891287_-vector-vec_avg-vec_sum
item_id: 42725412891287
votes: 0
tags: [forum, general]
---

# 【VECTOR 字段解锁】vec_avg / vec_sum / vec_max / vec_count 四个聚合算子实测可用

## Observations
- [summary] 之前一直以为 VECTOR 类型字段在 FASTEXPR 里是死路（裸用必 400），最近实测发现：用 vec_avg() / vec_sum() / vec_max() / vec_count() 包一层就能把向量字段转成标量，8/8 全部通过，0 报错。

这直接解锁了一大批之前被跳过的基本面 / 分析师类字段（比如 CHN 的 china_funda_data 600+ 字段、model170 等基本都是 VECTOR 类型）。

三个踩坑经验：
① 裸用向量字段会 400，必须包 vec_* 聚合算子；
② vec_avg 对覆盖率敏感，低覆盖字段建议配合 vec_count + trade_when 过滤空值，避免 NaN 拖累；
③ A股基本面原始值是负向的（高质量 → 低未来收益），翻号后 |S| 能到 0.8–0.9，单腿虽然弱，但和量价信号正交，很适合做双类别组合、一次提交点两座塔。

抛砖引玉，欢迎补充其它 VECTOR 字段的用法和坑。
- [code_template] `vec_avg() / vec_sum() / vec_max() / vec_count()`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
