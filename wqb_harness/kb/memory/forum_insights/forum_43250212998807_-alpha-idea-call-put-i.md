---
title: "【Alpha Idea】期权隐含波动率偏斜：Call/Put IV 价差里的定价偏差"
type: forum_insight
permalink: memory/forum_insights/forum_43250212998807_-alpha-idea-call-put-i
item_id: 43250212998807
votes: 0
tags: [forum, general]
---

# 【Alpha Idea】期权隐含波动率偏斜：Call/Put IV 价差里的定价偏差

## Observations
- [summary] 1. 核心 Idea

同样是这只股票、同一个到期日，
看涨期权（call）的隐含波动率（IV）和看跌期权（put）的 IV 往往并不相等
。这个差——也就是常说的「波动率偏斜 / volatility skew / smirk」——不是技术噪声，它背后有非常直接的经济含义：
它衡量了市场愿意为「上行收益」和「下行保护」分别支付多少钱

经典现象是 put IV > call IV（左偏/负偏斜），因为投资者对暴跌有更强的恐惧和避险需求，愿意为下行保护（put）支付溢价。而横截面上，
哪些股票的偏斜更陡、哪些更平，其实传递了市场对它们未来收益分布的定价偏差

这个直觉有扎实的学术支撑：Xing, Zhang & Zhao（2010,
Journal of Finance
, "What Does the Individual Option Volatility Smirk Tell Us About Future Equity Returns?"）发现，
个股层面的 volatility smirk 越陡（put IV 相对 call IV 越高），该股票未来收益越低
。也就是说，被市场「过度避险」的股票，往往后续表现更差——这恰好可以翻译成一个可交易的横截面信号。

所以我的核心假设是：
call/put 隐含波动率的价差（或比值）是一个能反映「风险定价不对称」的因子；对它做横截面标准化后，可以做多偏斜平缓、做空偏斜陡峭的股票，赚取市场定价偏差回归的收益。

2. 数据处理

用到的字段类型
：BRAIN 里的期权隐含波动率系列——同一到期期限下的
看涨 IV 字段
和
看跌 IV 字段
（不同到期天数的版本）。以下为保护策略细节，不列出具体字段名与精确参数。

清洗与对齐步骤
：

配对
：取同一到期期限 d 的 call 和 put，保证比较的是同一个时间截面上的上下行定价。

缺失回填
：期权数据在个股停牌、无成交、合约不活跃时会有 NaN，用时间序列回填算子做前向回填，避免信号断点。

去极值
：IV 在极端行情（财报、并购）会出现尖峰，用 winsorize（约 4 倍标准差）截断离群值。

构造成对比值/差值
：核心特征用「比值」或「差值」两种形式；比值对量纲不敏感，差值则保留原始 IV 水平信息。

压缩与标准化
：比值/差值取 log 或 tanh 压缩肥尾，再做组内标准化（zscore / scale）。

3. 实现方式

为避免直接公开可复制的完整表达式，这里只给出
示意伪代码
（真实字段名、精确 lookback 与参数均已省略，请勿照抄）：

`# 伪代码示意（非可运行表达式）
skew = f( backfill(call_iv, L) op backfill(put_iv, L) ) # op = 差 或 比，f = log 或 tanh
signal = signed_power( group_normalize( ts_smooth(skew, H), group ), p )`

关键算子类型
：缺失回填（ts_backfill）、去极值（winsorize）、压缩/量纲归一（tanh / log）、时间平滑（ts_mean 类）、横截面标准化（group_scale / group_zscore）、保号非线性压缩（signed_power）。

Setting 面板选择及理由
：

Neutralization = 行业/统计中性化
：期权偏斜在不同行业（金融 vs 科技）有系统性差异，必须用行业或统计中性化把结构性差异剥离，只留下个股层面的定
- [code_template] `signed_power( group_normalize( ts_smooth(skew, H), group ), p )`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
