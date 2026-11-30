---
title: "缺失值不是零：ts_backfill 的补缺哲学"
type: forum_insight
permalink: memory/forum_insights/forum_43789937766807_-ts_backfill
item_id: 43789937766807
votes: 0
tags: [forum, general]
---

# 缺失值不是零：ts_backfill 的补缺哲学

## Observations
- [summary] 缺失值不是零：ts_backfill 的补缺哲学

现实数据永远有洞。洞怎么补，比洞本身更能体现研究者的口径观。先把原则讲清楚：
缺失 ≠ 零
。把一个没数据的日子填成 0，等于宣称"没发生"，而很多时候只是"没披露"。

平台给的补缺工具是一套组合拳：

`ts_backfill(x, d)`
：用过去 d 天内最近一个有效值，替掉缺失。它是补低频数据的首选——月度指标在日线序列里，用最近一次已披露值填充，语义上最接近"当时市场能看到的"。

`kth_element(x, d, k)`
：取 d 天窗口中第 k 个值，
`ignore="NaN"`
模式下可以跳过缺失取第 k 个非缺值——比 backfill 更可控。

`last_diff_value(x, d)`
：取"最近一次与当前不同的值"，适合补"变动事件"的回顾。

`ts_count_nans(x, d)`
：数缺失个数。它常被当成辅助字段用——缺得越多的标的，其信号可信度越低，可以给它打折或剔除。

`group_backfill(x, group, d)`
：用
同组、近 d 天、经 winsorize 后的组均值
补缺失。当个体缺数据但行业整体有数据时，这是最合理的一档替代。

工程习惯上，我会给每个研究管道写一行"补缺声明"：用什么补、补到哪、缺多少算不可信。回测时尤其要注意 backfill 的窗口方向——只能向前看已发生的数据，任何把未来值带进来的"补全"，都是前视偏差的温床。
- [code_template] `ts_backfill(x, d)`
- [code_template] `ts_count_nans(x, d)`
- [code_template] `group_backfill(x, group, d)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
