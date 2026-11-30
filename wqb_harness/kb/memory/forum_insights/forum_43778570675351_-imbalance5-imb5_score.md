---
title: "【Imbalance5】imb5_score 逐年衰减的实测形状与口径核对（USA/D1/TOP3000）"
type: forum_insight
permalink: memory/forum_insights/forum_43778570675351_-imbalance5-imb5_score
item_id: 43778570675351
votes: 0
tags: [forum, high_turnover, low_fitness, low_sharpe, concentrated_weight]
---

# 【Imbalance5】imb5_score 逐年衰减的实测形状与口径核对（USA/D1/TOP3000）

## Observations
- [summary] `imb5_score`
的衰减不是平缓下滑，更像前后两段。USA/D1/TOP3000、decay=0、SUBINDUSTRY、truncation=0.05，裸字段逐年 Sharpe：2014 5.23、2015 2.85、2016 1.29、2017 1.43、2018 2.15、2019 -0.04、2020 -0.69、2021 0.43、2022 0.76、2023 -0.46；整体 0.85 / fitness 0.31 / 换手 0.25。前五年只有一年低于 1.3，后五年三年为负、两年没回到 0.8。

对口径会发现方向从一开始就偏了：官方描述是 SHIELD-OIL composite score (0-1) indicating resilience/advantage in oil shock regimes，数据集
`imbalance5`
名为 Oil Price Resilience Scores，整条只有两个字段（
`imb5_score`
、
`imb5_mktcap`
）。真正的订单失衡在另一条数据集
`imbalance1`
（Imbalance Shares Data，
`imb1_imbalance`
、
`imb1_value`
，coverage 0.4059）。它是按情景打分的横截面状态分，不是逐日微观结构流量；当"5 分钟失衡"来配微观结构故事，算子选型就架在错误假设上。

状态分的特点是排序几乎不动，这正好解释"逐年不如前一年"的形状：裸字段换手 2014-2022 一直卡在 0.21-0.23，十年没变，长窗算子（144/252）叠上去只是把同一份静态排序再放大一次。真正带变化的是另一个量：
`ts_delta(imb5_score, 22)`
换手 0.50，也是同批 6 个变体里 2023 唯一没转负的（0.92，其余 -0.29 ~ -0.51）。

两个可以直接复核的记号：裸字段换手 2023 从 0.21 抬到 0.51；数据集元信息
`dateUpdated`
停在 2023-11-01，同区 337 条数据集里 157 条已到 2026-03-01。

顺带一个坑：
`reverse(ts_entropy(imb5_score, 144))`
在 USA/D1/REGULAR 下报 inaccessible or unknown operator，一批 6 条里 2 条 ERROR、4 条被连带取消。覆盖也不是满格（field coverage 0.8669、dateCoverage 0.9507，GLB/D1 与 CHN 为 0、USA/D0 为 0），覆盖先塌的地方再叠算子也补不回来。
- [code_template] `ts_delta(imb5_score, 22)`
- [code_template] `ts_entropy(imb5_score, 144))`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
