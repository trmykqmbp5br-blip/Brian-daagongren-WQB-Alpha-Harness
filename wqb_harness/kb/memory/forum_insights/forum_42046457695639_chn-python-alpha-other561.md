---
title: "CHN Python Alpha实战: other561 + 参数选择心得 (27轮回测总结)"
type: forum_insight
permalink: memory/forum_insights/forum_42046457695639_chn-python-alpha-other561
item_id: 42046457695639
votes: 0
tags: [forum, low_sharpe]
---

# CHN Python Alpha实战: other561 + 参数选择心得 (27轮回测总结)

## Observations
- [summary] 在CHN TOP2000U delay=1跑了27轮Python Alpha回测，分享一些实战数据。
数据集
：other561 (Retail trading activities from Virtual Portfolios)
核心信号
：bs_ratio = -buy_users/(sell_users+1)
关键参数发现
：

SECTOR中性化 Sharpe +1.32 vs SUBINDUSTRY Sharpe -1.67 — 差了3个Sharpe点

decay=5 vs decay=10 — 低decay在CHN更有效

volume filter (adv20低于15%剔除) 对降噪效果明显

Power 3.0 vs 2.5 vs 3.5 — 3.0最优

最好结果
：N1rYPdbL, Sharpe 5.06, 全部IS检查PASS (SECTOR+decay5+power3.0+vol filter)
反面教训
：
1. 论坛常见的 signal*(1+rank(reversal)) 模板对bs_ratio不适用 — 从+1.32降到-0.63
2. other715 (Snapshot Grouping/行业分类) 在Python Alpha里全部FAIL
3. other561的其他字段 (first_buy, total_active, avg_trade) 独立信号都很弱
结论：CHN Python Alpha中，other类数据集只有buy/sell ratio能产出可提交alpha，参数选择比信号构造更重要。
- [code_template] `rank(reversal))`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[LOW_SHARPE]]
