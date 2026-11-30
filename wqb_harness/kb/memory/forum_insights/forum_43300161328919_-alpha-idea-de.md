---
title: "【Alpha Idea】从'分析师上调'到'组内归一'一个 DEU 盈利预测修正因子的完整挖掘记录"
type: forum_insight
permalink: memory/forum_insights/forum_43300161328919_-alpha-idea-de
item_id: 43300161328919
votes: 0
tags: [forum, high_turnover, low_fitness, low_sharpe, low_margin]
---

# 【Alpha Idea】从"分析师上调"到"组内归一"一个 DEU 盈利预测修正因子的完整挖掘记录

## Observations
- [summary] 参加征文，不想写虚的。下面按要求的五块来，数字都是平台真实回测，不是脑补。

一、核心 Idea

"分析师上调盈利预测能赚钱吗？"这问题老掉牙了，但我把它换了个问法：
别问"谁被上调最多"，要问"同一行业里，谁比同行被上调得狠"

逻辑很简单：整个汽车板块一起被上调时，你做多"上调最多"那只，其实是在做多汽车，不是真信号。我要的是行业内部的相对差。BRAIN 有
`group_scale`
这种"组内归一"算子，正好能干这事。一句话的 idea，后面全是围着它打磨。

二、数据处理

用的是 analyst7 域两个字段：

`est_12m_gps_raised_1wk`
：近 1 周 EPS 上调（短期、快）

`est_12m_gps_raisednum_4wks`
：近 4 周上调家数（中期、稳）

两个窗口一起用，短期惊喜 + 中期确认，比赌一个窗口稳。处理就两步：各自 rank（拉到同量纲），然后等权相加。我没加权——试过，权重在 1.0~1.3 之间是平的，没差别，等权最干净。

（实话：这步我花时间最少，BRAIN 字段质量够高，功夫在后面。）

三、实现方式

初版很朴素，sector 内 z-score：

`group_zscore(rank(est_12m_gps_raised_1wk) + rank(est_12m_gps_raisednum_4wks), sector)`

DEU/TOP500/D1，MARKET 中性，S=1.70/F=1.38/TO=14%，零 FAIL，能用。

但我想多抠点 margin。让 AI 把没用过的算子列出来挨个试，撞上一个反直觉的：
`group_scale`
（组内 min-max）比
`group_zscore`
更好：

`group_scale(rank(est_12m_gps_raised_1wk) + rank(est_12m_gps_raisednum_4wks), sector) + MARKET`

Sharpe 差不多，但 Fitness 涨、换手降、margin 涨。为啥？组内 min-max 把"组内相对差"拉满，极端票权重还被压住，换手自然低。

反直觉点：另一条 ASI 线上我用
`ts_scale`
（时序 min-max）反而烂了——
min-max 好不好，看它作用在截面还是时序
。decay 我也扫了 0/2/3，纯调 decay 没用（TO 降了但收益降更快，F 反降），所以终版 decay=0。

四、潜在抽象的模板

往上抽一层，这是个能复用的模板：

组内相对强度 = 组内归一( rank(A) + rank(B), 分组维度 ) + 全局中性化

信号 A/B：任意有方向的字段，不限于分析师

分组维度：sector / industry（我验过 sector 更好）

组内归一：截面层用
`group_scale`
，别用
`group_zscore`

要不要"短期 + 中期"双腿

不是空说，有交叉验证。另一条 DEU 运营效率因子，同构思路——"水平 + 自身变化量双腿"：

`ts_mean( rank(operating_efficiency_component_raw_score) + rank(ts_delta(operating_efficiency_component_raw_score, 36)), 2 ) + MARKET`

S=1.73/F=1.58/TO=9.91%，零 FAIL，权重集中也过。两条因子说明：
别裸排名，做组内相对 + 双腿互补
，在 DEU 至少两次成立。

换市场呢？我把这模板挪到 ASI
- [code_template] `group_zscore(rank(est_12m_gps_raised_1wk) + rank(est_12m_gps_raisednum_4wks), sector)`
- [code_template] `group_scale(rank(est_12m_gps_raised_1wk) + rank(est_12m_gps_raisednum_4wks), sector)`
- [code_template] `rank(A) + rank(B), 分组维度 )`
- [code_template] `ts_mean( rank(operating_efficiency_component_raw_score) + rank(ts_delta(operating_efficiency_component_raw_score, 36)), 2 )`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
