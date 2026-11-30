---
title: "【Alpha Idea】期权价格行业残差动量：opt1 在 IND 市场的因子化尝试"
type: forum_insight
permalink: memory/forum_insights/forum_43319751480599_-alpha-idea-opt1-in
item_id: 43319751480599
votes: 0
tags: [forum, high_turnover, low_fitness, low_sharpe, concentrated_weight, low_margin]
---

# 【Alpha Idea】期权价格行业残差动量：opt1 在 IND 市场的因子化尝试

## Observations
- [summary] 一、写在前面

之前写过一篇行业中性化残差信号IND模板的帖子，后来在挖IND的ATOM塔时，把这套思路迁移到了期权数据集opt1上，意外地能稳定出货。opt1是IND市场的期权价格数据集，用的人不多，属于竞争小的蓝海，PC普遍不高。

这篇帖子分享我用opt1在IND市场跑出的3个已提交的ATOM alpha，核心都是同一个骨架：期权价格时序排名的"拥挤反转"——用原始信号的时序排名，减去行业中性化后的时序排名，捕捉个股期权价格相对行业的强弱偏移。

二、核心Idea：期权价格的行业残差动量

2.1 经济逻辑

期权市场是机构和对冲资金的主战场，期权价格的边际变化往往领先于正股。当一只股票的期权价格在时序上持续走强（排名上升），但同时期的行业整体期权价格也在走强，那这里面有相当一部分是行业beta而非个股alpha。

把行业部分剥离掉（group_neutralize后做同样的时序排名），两个排名相减，剩下的就是"期权价格相对行业的独立动量"：

- 差值为正：期权价格强于行业，资金在独立布局该股的期权，预示正股上行
- 差值为负：期权价格弱于行业，期权端资金撤离，预示正股走弱

2.2 为什么放在IND

1. IND期权市场参与者结构以散户+本地机构为主，定价效率不如USA，错误定价更多
2. opt1数据集在IND覆盖了TOP500的主要期权标的，vec_sum聚合后信号稳定
3. IND行业分化明显，subindustry/industry中性化后的残差信号更强
4. 用的人少，PC友好，这次三个alpha提交时PC都在0.5以下

三、三个具体因子

3.1 因子一：signed_power增强版（opt1_price_close_opt，Sharpe 2.10）

signed_power(ts_scale(ts_rank(ts_backfill(vec_sum(opt1_price_close_opt),53),84), 59), 0.59) - signed_power(ts_scale(ts_rank(group_neutralize(ts_backfill(vec_sum(opt1_price_close_opt),53), subindustry),84), 59), 0.59)

字段：opt1_price_close_opt（期权调整收盘价）
设置：Decay=3，Neutralization=REVERSION_AND_MOMENTUM，Truncation=0.03
指标：Sharpe 2.10 / Fitness 1.52 / Turnover 26.1% / PnL 1420万

设计思路：
1. vec_sum把VECTOR类型的期权数据聚合成MATRIX
2. ts_backfill(53)填补缺失，ts_rank(84)做约4个月的时序排名
3. ts_scale(59)压缩到0-1区间
4. signed_power(x, 0.59)幂变换：放大强信号，压缩弱信号，0.59这个指数是网格搜索出来的，0.5-0.7之间都比较稳
5. 原始分支减去subindustry中性化分支，得到行业残差

这个版本的特点是信号强、turnover略高（26%），适合对margin要求不苛刻的场景。

3.2 因子二：group_backfill稳健版（pt1_price_close_ini，Sharpe 1.79）

group_backfill(winsorize(ts_rank(ts_backfill(vec_sum(opt1_price_close_ini),5),45),std=2), industry, 30) - group_backfill(winsorize(ts_ra
- [code_template] `signed_power(ts_scale(ts_rank(ts_backfill(vec_sum(opt1_price_close_opt),53),84), 59), 0.59)`
- [code_template] `signed_power(ts_scale(ts_rank(group_neutralize(ts_backfill(vec_sum(opt1_price_close_opt),53), subindustry),84), 59), 0.59)`
- [code_template] `ts_backfill(53)填补缺失，ts_rank(84)`
- [code_template] `ts_scale(59)`
- [code_template] `signed_power(x, 0.59)`
- [code_template] `group_backfill(winsorize(ts_rank(ts_backfill(vec_sum(opt1_price_close_ini),5),45),std=2), industry, 30)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
