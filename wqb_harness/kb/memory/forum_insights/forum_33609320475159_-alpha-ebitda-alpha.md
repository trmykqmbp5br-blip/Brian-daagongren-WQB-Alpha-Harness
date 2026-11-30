---
title: "【alpha灵感】基于EBITDA的多维度Alpha价值挖掘"
type: forum_insight
permalink: memory/forum_insights/forum_33609320475159_-alpha-ebitda-alpha
item_id: 33609320475159
votes: 0
tags: [forum, low_fitness, low_sharpe, self_correlation]
---

# 【alpha灵感】基于EBITDA的多维度Alpha价值挖掘

## Observations
- [summary] 众所周知，像FCF，OCF这样的财务指标通常可以对Alpha因子产生巨大的影响，但在实际的Alpha因子挖掘中，我常常发现当我得到一个各项指标很好的相关因子时，往往会因为自相关性太高而不能提交，这通常是因为这类因子已经被大量提交过了，这就需要去创新性的发现一些有意思的财务指标，就比如EBITDA，中文叫“息税折旧摊销前利润”，一个具有极大Alpha潜力的指标。

通俗的讲，EBITDA是企业剔除利息、税收、折旧和摊销影响后的经营性利润，可以反映一个公司的核心经营盈利模式，它相比其他的指标最大的特点是它格外“纯净”，它不考虑政策，不考虑税收以及资本结构，也因此它可以在一定程度上消除行业，地域壁垒，让它的相对指标能够对比不同行业或不同地区。举个例子，一家软件公司的毛利率为90%，但固定资产很少，而另一家制造业公司的毛利率为30%，但有很多机器设备，如果按照ROE（净资产收益率）去比较，肯定是软件公司更高，但如果采用EBITDA/总资产比较，我们会发现变化很大，甚至可能结果是制造业公司更好。从这就可以看出端倪，EBITDA让你能够公平地比较不同行业的公司，就像用同样的标准衡量不同运动项目的运动员。

接下来给出EBITDA的计算公式去方便大家理解这个经营指标。

`EBITDA = Net Income（净利润） + Interest Expense（利息费用） + Taxes（所得税） + Depreciation（折旧） + Amortization（摊销）`

现在也许我们能够理解EBITDA所谓的纯净性了，那该如何将他运用在实际的Alpha因子挖掘中呢，这就需要我们去运用EBITDA的特点，构建一些“对比型”或“归一化”因子。比如，把EBITDA和企业价值（Enterprise Value, EV）结合，得到著名的EV/EBITDA因子。

`ts_delta(anl4_ebitda_low / enterprise_value, 120)`

其中，enterprise_value（企业价值）= 市值 + 有息负债 - 现金，让我们看看这这个因子的pnl曲线。

能看出这个因子的表现很差。

为此，我添加group_rank以求增加夏普值。

`group_rank(ts_delta(anl4_ebitda_low / enterprise_value, 120) , densify(industry))`

显然因子得到了提升，但还是不够好。于是我尝试去通过调整到更小的universe和更大的decay，这样通常可以得到更大的fitness。

得到的pnl曲线如图。
- [code_template] `ts_delta(anl4_ebitda_low / enterprise_value, 120)`
- [code_template] `group_rank(ts_delta(anl4_ebitda_low / enterprise_value, 120) , densify(industry))`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[LOW_FITNESS]]
