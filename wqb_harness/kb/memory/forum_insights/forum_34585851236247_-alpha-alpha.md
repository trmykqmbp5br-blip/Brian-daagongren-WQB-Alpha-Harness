---
title: "【内容不符直通不通过】【Alpha灵感】新闻流持续性的Alpha因子研究"
type: forum_insight
permalink: memory/forum_insights/forum_34585851236247_-alpha-alpha
item_id: 34585851236247
votes: 0
tags: [forum, general]
---

# 【内容不符直通不通过】【Alpha灵感】新闻流持续性的Alpha因子研究

## Observations
- [summary] 引言（Introduction
）

在金融市场中，信息流动对投资者预期和资产价格具有关键影响。随着结构化新闻数据集的快速发展，研究者和实务界越来越关注新闻情绪与报道数量对股票回报的影响。已有大量研究探讨了情绪对市场的预测能力，但“新闻供给的持续性”（即公司被新闻报道的频率）相对较少受到关注。本文提出一个新的新闻类 Alpha 因子，将长期新闻报道惯性与短期新闻冲击相结合。通过在行业内部进行横截面标准化，该因子能够捕捉投资者注意力未被即时反映到价格中的横截面差异。

相关研究（Related Works
）

已有文献揭示了新闻对金融市场的多种作用机制：

媒体与情绪： Tetlock (2007) 发现，媒体负面情绪可以预测股票价格的下跌压力。

媒体报道与回报： Fang 与 Peress (2009) 指出，报道较多的公司未来回报较低，说明过度关注可能导致高估。

媒体的因果作用： Engelberg 与 Parsons (2011) 提供证据表明，本地媒体报道可以直接驱动交易活跃度。

注意力分配： Barber 与 Odean (2008) 发现，个人投资者更倾向于买入有显著新闻的股票，体现了有限注意力假说。

信息扩散： Hong 与 Stein (1999) 提出理论模型，认为信息扩散具有滞后性，导致价格存在可预测的动量与反转效应。

本文在上述研究的基础上，提出了一个强调新闻供给持续性与短期冲击交互作用的新型因子。

研究方法（Research Methodology
）

3.1
数据来源

研究使用的主要数据集包括：

nws12_prez_provider：公司在新闻源中出现的频率（新闻供给持续性）。

3.2
因子构建

提出的 Alpha 因子定义为：group_zscore(ts_product(winsorize(ts_backfill(vec_sum(nws12_prez_provider), 120), std=4), 5),densify(sector))

步骤说明：

对过去120日的新闻流量进行汇总与缺失值回填（ts_backfill）。

使用4标准差缩尾（winsorize），降低极端值影响。

计算5日滚动乘积（ts_product），捕捉短期新闻冲击的持续性。

在行业内做标准化（group_zscore），消除行业层面的系统性差异。

3.3
策略设计

做多因子值高的股票；

做空因子值低的股票。

实证结果（Result
）

研究覆盖美国股票市场 2018–2023 年的样本期。

累计收益表现： 回测结果显示，该因子在样本期内的累计 PnL 呈现平稳上升趋势（见图），表现稳健。

市场冲击期： 在2020年疫情冲击期间，该因子依然保持预测能力，说明新闻供给的持续性在信息不对称放大时更加显著。

风险调整回报： 因子实现了与现有新闻类策略相当的风险调整收益率。
- [code_template] `group_zscore(ts_product(winsorize(ts_backfill(vec_sum(nws12_prez_provider), 120), std=4), 5),densify(sector))`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
