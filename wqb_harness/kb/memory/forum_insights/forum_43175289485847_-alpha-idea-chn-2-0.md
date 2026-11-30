---
title: "【Alpha Idea】高门槛区的机构模型底盘——CHN区2.07门槛下破解robust死锁的三层结构"
type: forum_insight
permalink: memory/forum_insights/forum_43175289485847_-alpha-idea-chn-2-0
item_id: 43175289485847
votes: 0
tags: [forum, low_sharpe, low_sub_universe_sharpe, low_robust_universe_sharpe]
---

# 【Alpha Idea】高门槛区的机构模型底盘——CHN区2.07门槛下破解robust死锁的三层结构

## Observations
- [summary] 一、核心 Idea

灵感来源
：CHN 是公认的高竞争区。我们进区第一天先做了件事：用最朴素的价格动量表达式

`rank(ts_delta(close, 5))`

跑了一次回测，然后去读返回结果里
`is.checks`
中
`LOW_SHARPE`
的
limit 值——实测 CHN 门槛是 2.07
（对比 GBR / DEU 只有 1.58）。
一次回测读出区域的竞争水位，这 1 次回测能省后面 30 次弯路。

高门槛只是第一道墙。第二道墙更隐蔽：最初在 CHN 试散户情绪、热度类信号，主指标偶尔能冲上去，但 robust 系列检查（LOW_ROBUST_UNIVERSE_* / LOW_SUB_UNIVERSE）几乎必挂。用市值门控诊断：

`if_else(rank(cap) > 0.5, signal, 0)`

Sharpe 崩塌——
信号 100% 集中在小盘
。散户类信号在 CHN 天然扎堆小票，而稳健域检查恰恰在小盘上"卸你的力"。

逻辑转向
：既然小盘是死路，就把思路反过来——
机构模型数据（券商研报盈利预测、机构评级、机构持仓衍生指标）只覆盖中大盘
，天然规避小盘噪声；且 CHN 机构化程度持续提升，机构一致预期的修正领先于散户情绪扩散。

为什么可能有效
：机构数据是"已经被市场里最专业的一批人加工过的信息"，它的修正方向在小盘噪声里几乎不存在；在 2.07 的高门槛区，你需要的是信号在
宽谱股票池上都成立
，机构覆盖结构恰好提供了这个底盘。

二、数据处理

核心数据集与字段
（CHN / TOP2000U / Delay 1，均为平台在售数据）：

角色

数据集

字段

类型

覆盖

说明

底盘

Valuation Momentum Data（model39）

`mdl39_val_mo_sector_rank`

MATRIX

100%

估值动量模型的行业内 1–100 排名，全池覆盖

底盘备选

Combined Alpha Model（model243）

`mdl243_country_rank`
/
`mdl243_sector_rank`

VECTOR

~92%

StarMine 综合模型排名，需
`vec_avg`
压缩

强信号点缀

Stock Selection from Accounting-based Factors（model138）

`mdl138_in_4idp`

VECTOR

~99%

4 季度净收入业绩偏离指数（PDI 家族中社区使用最多的字段）

修复剂

Analyst Revisions（model26）

`mdl26_ep_sector_percentile_fy1`

MATRIX

~61%

FY1 盈利收益率（E/P）的行业内百分位，该数据集社区使用量第一的字段

处理要点
：

覆盖优先于信号强度
。底盘字段的筛选标准第一条是覆盖范围（中大盘全覆盖），第二条才是单字段回测表现。覆盖有缺口的数据当底盘，稳健域检查会从缺口处塌陷。
- [code_template] `rank(ts_delta(close, 5))`
- [code_template] `if_else(rank(cap) > 0.5, signal, 0)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[LOW_SHARPE]]
