---
title: "【Alpha Idea】涨停板封板强度因子 - WorldQuant BRAIN 回测代码"
type: forum_insight
permalink: memory/forum_insights/forum_43211231294103_-alpha-idea---worldqua
item_id: 43211231294103
votes: 0
tags: [forum, concentrated_weight]
---

# 【Alpha Idea】涨停板封板强度因子 - WorldQuant BRAIN 回测代码

## Observations
- [summary] `使用方式：
1. 在 WorldQuant BRAIN 平台上创建 Alpha
2. 将下方的 alpha expression 粘贴到 BRAIN 的 Expression 框中
3. Setting 面板按注释配置
4. 或者用 BRAIN API 批量提交（见末尾）

作者：[你的名字]
日期：2026-09
市场：A股 ±10% 主板
"""

# ============================================================
# Part 1: BRAIN Alpha Expressions（直接粘贴到BRAIN平台）
# ============================================================

# ----------------------------------------------------------
# Alpha 1: 封板强度基础版（单因子 - 封单比代理）
# ----------------------------------------------------------
# 逻辑：涨停后，用"涨停持续时间占比"作为封板强度的代理
# （因为BRAIN没有直接的封单量数据，需要构造代理变量）
#
# 核心思路：
# - 涨停 = close == round(close_delayed * 1.10, 2)
# - 封板强度代理 = 涨停分钟数 / 全天交易分钟数
# - 弱封板（涨停时间短）→ 次日反转

ALPHA_1_EXPRESSION = """
# Step 1: 涨停识别（日频）
# close_delayed = delay(close, 1) 即前收盘价
limit_up = (close / delay(close, 1)) >= 1.098 # 考虑四舍五入误差，用1.098代替1.10

# Step 2: 涨停强度代理 - 用日内的high/close偏离度
# 如果是强封板，high ≈ close（没有开板）
# 如果是弱封板，high > close（曾经开板）
seal_proxy = 1 - (high - close) / close

# Step 3: 结合涨停信号
# 只在涨停股票中有值，非涨停设为0
factor = limit_up * seal_proxy

# Step 4: 截面标准化
factor = (factor - ts_mean(factor, 20)) / (ts_std(factor, 20) + 1e-8)
"""

# BRAIN Setting 配置说明：
# - Universe: A股全市场 (China A Share)
# - Neutralization: Market + Level1Sector
# - Truncation: 3σ
# - Decay: Linear 5
# - Rebalancing: Daily
# - Holding Period: 5 days

# ----------------------------------------------------------
# Alpha 2: 涨停开板次数因子
# ----------------------------------------------------------
# 逻辑：用分钟数据计算"开板次数"
# BRAIN的分钟数据操作符：ts_count, ts_sum

ALPHA_2_EXPRESSION = """
# 分钟频数据
# vwap_minute = 分钟VWAP
# volume_minute = 分钟成交量

# 涨停分钟标记
limit_price = round(close_delayed * 1.10, 2)
is_limit_minute = (vwap_minute >= limit_price * 0.998)

# 开板次数：从涨停状态变为非涨停状态的次数
# 用 ts_sum(diff(is_limit_minute) < 0) 计算状态切换
board_breaks = ts_sum(cond(diff(is_limit_minute) < 0, 1, 0), 390)

# 封板时间占比
seal_ratio = ts_sum(is_limit_minute, 390) / 390

# 综合因子：封板时间占比高 + 开板次数少 = 强封板
factor = seal_ratio - 0.1 * l`
- [code_template] `ts_mean(factor, 20)) / (ts_std(factor, 20) + 1e-8)`
- [code_template] `ts_sum(diff(is_limit_minute) < 0)`
- [code_template] `ts_sum(cond(diff(is_limit_minute) < 0, 1, 0), 390)`
- [code_template] `ts_sum(is_limit_minute, 390)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[CONCENTRATED_WEIGHT]]
