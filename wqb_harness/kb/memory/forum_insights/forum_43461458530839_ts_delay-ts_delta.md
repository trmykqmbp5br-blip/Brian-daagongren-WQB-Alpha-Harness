---
title: "ts_delay 和 ts_delta:一步之差,意思完全不同"
type: forum_insight
permalink: memory/forum_insights/forum_43461458530839_ts_delay-ts_delta
item_id: 43461458530839
votes: 0
tags: [forum, general]
---

# ts_delay 和 ts_delta:一步之差,意思完全不同

## Observations
- [summary] 📐 一个管"过去",一个管"变化"

算子

返回的是

典型问句

`ts_delay(x, d)`

d 天前的值

昨天的数是多少

`ts_delta(x, d)`

今天和 d 天前的差

这段时间变了多少

⚠️ 一个很常见的混用

想表达"最近的变化",却只写了 delay——结果拿到的是
一个水平值,不是一个变化量
。水平值往往带有很强的横截面差异(大公司天然数值大),直接拿去比较,很容易变成"选大票"而不是"选在变化的票"。

这也是为什么同一份逻辑,把 delay 换成 delta 之后,结果可能完全换一个样子——不是参数变了,是
问的问题变了

先问清楚你要的是"状态"还是"变化",这两个算子的选择就没有悬念了。

💬 想听听大家

你们写表达式时,会不会习惯性地先用 delay 做个基准,再考虑要不要换成 delta?有没有踩过这个坑?
- [code_template] `ts_delay(x, d)`
- [code_template] `ts_delta(x, d)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
