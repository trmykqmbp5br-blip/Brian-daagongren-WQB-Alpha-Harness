---
title: "一个很小但很有用的工具：Alpha Backtest Ledger，避免重复回测"
type: forum_insight
permalink: memory/forum_insights/forum_40857367883159_-alpha-backtest-ledge
item_id: 40857367883159
votes: 0
tags: [forum, high_turnover, low_fitness, low_sharpe, low_sub_universe_sharpe, concentrated_weight]
---

# 一个很小但很有用的工具：Alpha Backtest Ledger，避免重复回测

## Observations
- [summary] 4月初拿到有条件顾问之后，经历一段时间后，我发现一个很实际的问题：真正消耗精力的，很多时候不是写出一个 Alpha，而是管理大量 Alpha 的回测状态。

尤其是当 API / Notebook 提交和平台页面手工提交两条线同时存在时，问题会更明显（尤其是中途走开之后，或者注意力不集中的时候，简直就是灾难）：

1. API 跑过的 Alpha，后来又在平台手工跑了一遍。
2. 平台手工跑过的 Alpha，本地系统不知道，下一轮又被重复生成。
3. 同一个公式只是换了 alphaID、空格、换行或注释，看起来像新 Alpha，实际上是重复回测。
4. 有些 Alpha 处于 ERROR / RUNNING / DONE 状态，但没有统一记录，导致不知道该重试、跳过还是继续救。

所以我后来没有一开始就做复杂的 Orchestrator，而是先做了一个很小的 MVP：Alpha Backtest Ledger。

它只解决一个最小问题：

在任何 Alpha 被回测之前，先记录；
在任何 Alpha 被再次回测之前，先检查。

这个 Ledger 第一版甚至不需要数据库。CSV 或 Excel 就够。核心不是自动化，而是建立 API 和手工平台之间的统一状态表。

一、最小字段设计

我目前认为第一版只需要这些字段：

candidate_id
alpha_id
formula_hash
formula_text
settings_text
source
submitted_channel
status
platform_alpha_id
submitted_at
finished_at
sharpe
fitness
turnover
sub_universe
is_ladder
prod_corr
self_corr
checks_status
final_decision
notes

其中最关键的是：

alpha_id：方便人识别。
formula_hash：真正用于去重。
settings_text：记录 Delay / Decay / Neutralization / Truncation / Region / Universe / TestPeriod。
submitted_channel：API 或 MANUAL。
status：READY / RESERVED / RUNNING / DONE / ERROR / SKIPPED_DUPLICATE。
final_decision：SUBMIT / RESCUE / SEED / FREEZE。

二、为什么不能只用 alphaID 去重？

因为同一个公式可以换很多名字。

比如下面两个看起来不同：

#alphaID = TEST-A
rank(ts_rank(returns, 20))
#Settings: Delay=1, Decay=10, Neutralization=INDUSTRY, Truncation=0.08, Region=USA, Universe=TOP3000

#alphaID = TEST-B
rank(
ts_rank(returns,20)
)
#Settings: Universe=TOP3000, Region=USA, Truncation=0.08, Neutralization=INDUSTRY, Decay=10, Delay=1

但它们本质上是同一个实验上下文，不应该重复回测。

所以我会用 normalized formula + normalized settings 生成 formula_hash。
空格、换行、注释、alphaID 不应该影响 hash。
但是 Region / Universe / TestPeriod / Decay 等 Settings 变化，应该视为不同实验上下文。

三、核心代码片段 1：公式 hash

下面是一个最小版本的公式指纹代码。

import re
import hashlib

def extract_settings(alpha_block
- [code_template] `rank(ts_rank(returns, 20))`
- [code_template] `ts_rank(returns,20)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
