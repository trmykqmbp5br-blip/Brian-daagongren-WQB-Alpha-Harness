---
title: "【判读】LOW_INVESTABILITY_CONSTRAINED_SHARPE 是动态门槛不是固定 0.9：实测 limit 1.65 和 1.92"
type: forum_insight
permalink: memory/forum_insights/forum_43260566163735_-low_investability_constraine
item_id: 43260566163735
votes: 0
tags: [forum, low_fitness, low_sharpe, low_margin]
---

# 【判读】LOW_INVESTABILITY_CONSTRAINED_SHARPE 是动态门槛不是固定 0.9：实测 limit 1.65 和 1.92

## Observations
- [summary] 一个容易误判死刑的 check。家族里两个信号：raw Sharpe 2.36 的那个，constrained sharpe 0.88 FAIL；另一个 raw Sharpe 不高的，limit 居然是 1.92。同一家族两个不同的 limit 值——说明
这个门槛随收益水平动态缩放
（收益越高，约束后要求越陡）。
背后的经济含义：constrained sharpe 模拟的是给定的 book size（我们案例里 20M）下的可实现收益。中小盘 PEAD 类信号 raw Sharpe 漂亮，但容量约束一上，margin 从 6.3bp 掉到 2.9bp，fitness 从 1.32 掉到 0.33——
信号在纸面上成立，在资金规模上不成立
判读规则两条：

看 check 永远读
limit 字段
，不要凭记忆假设固定阈值——同样是 LOW_SHARPE 家族，不同 check、不同收益水平 limit 都不同；

同数据集 8/8 槽全部栽在同一个动态 check 上 = 容量结构性问题，
参数微调无解
，这是少数可以快速判死信号载体的情形（不用等十几批证据）。

顺带记两个 UNITS warning 的实例，这类 warning 不报错但语义退化：
① ts_regression(returns, X) 要求自变量带价格单位，拿无量纲的情感字段做自变量，回归静默退化成噪声；
② regression_neut(_, cap) 的第二参要求无量纲，而 cap 永远带价格×股本单位——任何数据集上直接用 cap 都会踩，要先 zscore。
想问大家：遇到 investability 类 FAIL，你们是换 universe 还是直接换信号载体？有没有容量约束下依然能打的信号形态？
- [code_template] `ts_regression(returns, X)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[LOW_FITNESS]]
