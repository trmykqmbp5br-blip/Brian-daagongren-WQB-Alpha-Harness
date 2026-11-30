---
title: "【alpha灵感】volatility波动率因子-可提交的alpha"
type: forum_insight
permalink: memory/forum_insights/forum_30680255378071_-alpha-volatility---alp
item_id: 30680255378071
votes: 0
tags: [forum, general]
---

# 【alpha灵感】volatility波动率因子-可提交的alpha

## Observations
- [summary] 根据波动率alpha原理，询问了大模型，大模型给出的代码经过语法调整后一把实现了可提交。

【代码】

# 定义样本期长度（100天）
sample_period = 100;

# 计算日内最大涨幅（当日最高价除以前一日收盘价 - 1）
daily_up_range = high/ts_delay(close, 1) - 1;

# 计算日内最大跌幅（当日最低价除以前一日收盘价 - 1）
daily_down_range = low/ts_delay(close, 1) - 1;

# 计算最大涨幅的标准差
up_volatility = ts_std(daily_up_range, sample_period);

# 计算最大跌幅的标准差
down_volatility = ts_std(daily_down_range, sample_period);

# 构建波动率因子（上行波动率减去下行波动率）
volatility_factor = up_volatility - down_volatility;

# 行业中性化处理
neutralized_factor = group_neutralize(volatility_factor, industry);

# 最终alpha信号
alpha = -neutralized_factor;

# 交易信号（负号表示因子值越小，预期收益越高）
trade_when(1, alpha, -1)

【解释】

为什么用上行波动率减去下行波动率？

在波动率策略中，上行波动率减去下行波动率的做法旨在捕捉价格波动的不对称性，这种不对称性可能包含有价值的市场信息。根据研究发现，波动率因子为负的股票往往在未来表现更好。这可能是因为：

风险溢价
：市场对下行风险波动大的股票要求更高的风险溢价，导致这些股票被低估

行为偏差
：投资者对损失的恐惧大于对收益的渴望，导致对下行波动大的股票定价过低

信息效率
：下行波动较大可能表明股票对负面信息反应更充分，价格更接近内在价值
- [code_template] `ts_delay(close, 1)`
- [code_template] `ts_std(daily_up_range, sample_period)`
- [code_template] `ts_std(daily_down_range, sample_period)`
- [code_template] `group_neutralize(volatility_factor, industry)`
- [code_template] `trade_when(1, alpha, -1)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
