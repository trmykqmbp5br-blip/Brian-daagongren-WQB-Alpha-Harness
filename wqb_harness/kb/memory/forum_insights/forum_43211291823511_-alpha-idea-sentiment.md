---
title: "【Alpha Idea】双字段 Sentiment：四个地区的组合方法与实现"
type: forum_insight
permalink: memory/forum_insights/forum_43211291823511_-alpha-idea-sentiment
item_id: 43211291823511
votes: 0
tags: [forum, high_turnover]
---

# 【Alpha Idea】双字段 Sentiment：四个地区的组合方法与实现

## Observations
- [summary] 我比较喜欢用
两个 sentiment 字段
做 Alpha。原因很简单：单个字段只能告诉我一种情绪状态，两个字段放在一起，才能比较“当前和平均”、“正面和负面”或者“两种负面情绪”的差别。

我在 USA、EUR、IND 和 GLB 都提交过双字段 sentiment Alpha。虽然字段不同，但都可以归纳为下面三个步骤：

双字段做法：
先用
`-`
、
`+`
或
`ts_covariance`
合并两个字段；再用时间序列 Operator 处理；最后用
`group_rank`
、
`group_neutralize`
或
`group_scale`
调整股票之间的差异。

目录：

为什么用双字段
｜
四个地区实现
｜
Operator 总结
｜
Settings
｜
回测
｜
通用模板
｜
改进方向

01｜核心 Idea：两个情绪字段互相做参照

Sentiment 字段容易受新闻数量、公司热度和极端事件影响。如果只使用一个字段，很难判断数值变化来自真正的新信息，还是该股票一直就有较高的新闻热度。

双字段可以提供一个参照：

当前值 − 平均值：
判断当前情绪有没有偏离平时；

负面字段与正面字段做
`ts_covariance`
：
判断两类情绪是否一起变化；

两个负面字段相减：
判断负面情绪内部是否一致；

两个低置信度字段相加：
寻找情绪最极端的出现时间。

我不是把四个地区强行套进同一个表达式，而是在每个地区都坚持“双字段互相验证”，再根据当地回测结果选择合适的 Operator。

02｜数据处理：四个地区的双字段实现

2.1 USA：当前排名减去平均排名

USA 使用 SNT27 的当前 Top75% ranking 和对应的 average ranking：

`a = vec_avg(snt27_top75pctranking_8);
b = vec_avg(snt27_top75pctrankingavg_9);
alpha = signed_power(
group_rank(hump(ts_delta(a - b, 5), hump=0.01), su`
- [code_template] `vec_avg(snt27_top75pctranking_8)`
- [code_template] `vec_avg(snt27_top75pctrankingavg_9)`
- [code_template] `group_rank(hump(ts_delta(a - b, 5), hump=0.01)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
