---
title: "请问如何提升 CHN 的 Robust universe Sharpe and Robust universe returns?"
type: forum_insight
permalink: memory/forum_insights/forum_23474393277719_-chn-robust-universe-sha
item_id: 23474393277719
votes: 0
tags: [forum, low_sharpe, low_robust_universe_sharpe]
---

# 请问如何提升 CHN 的 Robust universe Sharpe and Robust universe returns?

## Observations
- [summary] 这是我的alpha：

group = bucket(rank(cap),range ='0.25,1,0.25');

trade_when(volume>adv20,group_rank(1/volatility,group),abs(returns)>0.1);

请问如何提升 CHN market 下  alpha 的 Robust universe Sharpe and Robust universe returns? 他没有办法通过测试
- [code_template] `bucket(rank(cap),range ='0.25,1,0.25')`
- [code_template] `trade_when(volume>adv20,group_rank(1/volatility,group),abs(returns)>0.1)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[LOW_SHARPE]]
