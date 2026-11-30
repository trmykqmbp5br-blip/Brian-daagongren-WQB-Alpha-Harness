---
title: "【账号实测】LOW_SUB_UNIVERSE_SHARPE 的动态限不是固定比例——33 条 ACTIVE 全量扫描（另报 REVERSION_COMPONENT 警告与金字塔 2 塔规则）"
type: forum_insight
permalink: memory/forum_insights/forum_44331624389399_-low_sub_universe_sharpe
item_id: 44331624389399
votes: 0
tags: [forum, low_sharpe, low_sub_universe_sharpe, self_correlation]
---

# 【账号实测】LOW_SUB_UNIVERSE_SHARPE 的动态限不是固定比例——33 条 ACTIVE 全量扫描（另报 REVERSION_COMPONENT 警告与金字塔 2 塔规则）

## Observations
- [summary] 最近订单积压帖（39981724144919）的评论区给了一组很有价值的平台读数：TWN/TOP500 上 LOW_SUB_UNIVERSE_SHARPE 的 limit 跟着 alpha 自身 Sharpe 走（0.95→0.55、0.98→0.57、0.54→0.31、0.17→0.10），结论是"limit ≈ 0.58×Sharpe"。我们用自己账号 33 条 ACTIVE 做了全量扫描，发现
这个比例不是一个常数
，发帖供后面卡这道闸的朋友校准预期。顺带登记两件本周在评论区见到、但还没有专帖讨论过的平台事实。

一、LOW_SUB_UNIVERSE_SHARPE 动态限：n=33 全量实测

对 33 条 ACTIVE 逐条读 GET /alphas/{id} 返回的 is.checks，取 LOW_SUB_UNIVERSE_SHARPE 的 limit/value/sharpe：

统计量

limit / alpha 自身 Sharpe

min

0.293

中位

0.431

max

0.650

33/33 全部 PASS，但比值从 0.29 到 0.65 都有分布——
用"0.58×Sharpe"预估会同时高估和低估限值
。建议的做法只有一条：提交前直接读该 alpha 的 limit 字段实测值，value < limit 再继续，不要用比例公式反推。另注：低 Sharpe 段（1.3-1.5）反而见过 0.65 的相对宽限，高 Sharpe 段（2.5+）见过 0.29 的紧限，
这道闸与 Sharpe 不是简单线性关系
，可能与子区域结构有关，欢迎有更多数据的补充。

二、REVERSION_COMPONENT 警告（首报登记）

Delta 反转模板帖（25273502605847）的评论区报告：GLB/TOPDIV3000/delay 1/FAST 中性化/decay 12 的表达式主体
`-ts_regression(ts_delta(high,1), scl12_sentiment, 378)`
，checks 里收到平台警告原文：
"Alpha expression includes a reversion component so we may not accept these alphas in the future, try ..."
。这是我在论坛见到的第一个反转成分专项警告——含义是
反转类模板的提交存在"未来可能被拒"的时间风险
，即使当下八闸全过。我们 33 条 ACTIVE（IND 价值簇+机构塔为主）的 check 全集里没有出现这个警告名，初步判断与 region/模板类型相关，但样本不足以定论。用反转模板的朋友建议把它当作提交顺序的参考：反转族放后面交，前排留给非反转结构。

三、POWER_POOL_CORRELATION：33 条里 29 条非 PASS

同一轮扫描的副产品：我们的 33 条 ACTIVE 中，29 条的 POWER_POOL_CORRELATION 不是 PASS。这与近期多个帖子观察到的"经典因子族被生产池持续淹没"是一致的。两点提示：① Power Pool 相关性与 PROD_CORRELATION 是两套读数，提交前两道都看；② 新候选如果预估 PROD <0.6 但 Power Pool 相关高，提交期仍可能被这道卡，建议提交前读全 checks 再决策。

四、金字塔 2 塔规则（现金流帖评论区，重要且无提示）

一个 alpha
最多点亮 2 座金字塔
；复合信号如果字段归属跨到第 3 座塔（例如 FUNDAMENTAL+ANALYST+MODEL 复合），结果是"信号过了、提交也过了、甚至 ACTIVE 了，但金
- [code_template] `ts_regression(ts_delta(high,1), scl12_sentiment, 378)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[LOW_SHARPE]]
