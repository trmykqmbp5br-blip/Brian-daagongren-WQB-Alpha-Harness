---
title: "【操作符深度解析】days_from_last_change：用'静止天数'捕捉信号僵化与转折"
type: forum_insight
permalink: memory/forum_insights/forum_41703807997847_-days_from_last_change
item_id: 41703807997847
votes: 0
tags: [forum, high_turnover]
---

# 【操作符深度解析】days_from_last_change：用"静止天数"捕捉信号僵化与转折

## Observations
- [summary] 一、我们总在看"变"，但"不变"也是一种信号
论坛上大部分 Alpha 都在捕捉变化——动量变化、情绪变化、成交量变化。但当你把这个字段套上
`ts_delta(x, 5)`
的那一刻，你其实隐含了一个假设：这个字段天天都在更新。
现实中很多字段不是每日更新的。fundamental 类字段一季度才动一次，analyst 预测修正可能隔一两周才有一条新数据。在这些字段上，
`ts_delta`
测的不是"信号变化"，而是"有没有新数据"。
`days_from_last_change(x)`
返回的就是这个：距离上次 x 的值发生变化，已经过去了多少天。它测量的是
信号的陈旧度
二、三个使用场景
场景 1：过滤过时信号
在基本面字段上，如果
`days_from_last_change(earnings_yield) > 90`
，说明这家公司的最新财报已经超过一个季度没更新了。此时的 earnings_yield 值不是"最新状态"，而是"旧数据的残影"。
实战用法：
`trade_when(days_from_last_change(field) < 60, rank(field), 0)`
，只在数据还新鲜的时候交易。
场景 2：识别"公告真空期"
在 analyst 预测数据上，
`days_from_last_change(eps_forecast)`
连续走高说明分析师对这个股票"失声"了。失声通常有两种含义：要么市场预期已经充分一致不需要再修正（中性偏正面），要么公司出现了分析师集体回避的不确定性（偏负面）。
区分方法：把
`days_from_last_change`
和同期股价波动率叠加看——如果失声伴随低波动，更可能是共识稳定；如果失声伴随高波动，更可能是回避信号。
场景 3：低换手因子构造
`rank(20 - days_from_last_change(field))`
将更新越频繁的股票排在前面。这个表达式本身的 predictiveness 不算高，但它有一个绝佳属性：换手率天然低。因为只有当天有新数据的股票才会改变排名，大部分股票的位置保持稳定。适合作多因子组合中降低整体 turnover 的"压舱石"因子。
三、一个注意事项
`days_from_last_change`
在 FastExpr 和 Python Alpha 中的行为不同——FastExpr 看的是 Expression 计算结果的逐日变化，Python 里看的是底层数据的逐日变化。如果表达式中间有
`ts_mean`
做平滑，两边的 behavior 会不完全一致。建议在 FastExpr 里只用单层表达式验证逻辑。
- [code_template] `ts_delta(x, 5)`
- [code_template] `trade_when(days_from_last_change(field) < 60, rank(field), 0)`
- [code_template] `rank(20 - days_from_last_change(field))`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
