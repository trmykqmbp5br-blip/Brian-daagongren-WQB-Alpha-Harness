---
title: "rank 与 zscore：横截面标准化的两个性格"
type: forum_insight
permalink: memory/forum_insights/forum_43789946923415_rank-zscore
item_id: 43789946923415
votes: 0
tags: [forum, general]
---

# rank 与 zscore：横截面标准化的两个性格

## Observations
- [summary] rank 与 zscore：横截面标准化的两个性格

把一群股票同一天的某个指标放一起处理，两个算子几乎永远会出现在对话里：
`rank(x)`
与
`zscore(x)`
。它们干的是同一件事——让指标跨公司可比——但性格完全不同：

rank(x)
：只保留顺序信息，把值压到 [0,1] 的均匀分布。优点：彻底免疫极值和厚尾；缺点：丢掉"领先多少"的幅度信息——第一名和第二名之间差 1% 还是 50%，对 rank 来说没有区别。

zscore(x)
：保留幅度，用"离均值几个标准差"来表达。优点：含量更高；缺点：对离群点敏感，直接用容易被一两个极端值把整天的截面分布拖偏。

所以常见的做法是
搭配
：先用
`winsorize`
或
`truncate`
把极端值限制住，再做 zscore；或者干脆做 rank，再在外面套一层变换找回分布（见分位变换篇）。

还有两个细节：
`rank(x, rate=2)`
的 rate 控制排名值是连续型还是离散毗邻分布，
`rank_by_side(x)`
则把正负分开排——当信号天然分正负两侧时（比如净买量、盈余修正差），分侧排序能避免"正的那端挤在一起"。

最后的提醒：标准化永远
在每一天的截面上做
，而不是对整个历史做。跨时间混在一起算的 zscore，等于承认不同时期池子结构相同——这个假设通常不成立。
- [code_template] `rank(x, rate=2)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
