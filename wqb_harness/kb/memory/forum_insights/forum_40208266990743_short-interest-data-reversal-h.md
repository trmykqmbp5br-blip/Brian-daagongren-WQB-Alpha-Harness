---
title: "Short Interest Data & Reversal Hypothesis"
type: forum_insight
permalink: memory/forum_insights/forum_40208266990743_short-interest-data-reversal-h
item_id: 40208266990743
votes: 0
tags: [forum, high_turnover, low_fitness]
---

# Short Interest Data & Reversal Hypothesis

## Observations
- [summary] Hello BRAIN Community,

I have been exploring the Short Interest category, specifically
the Short Sell Dataset (shortinterest43), and wanted to share
some insights I discovered while building alphas.

My Hypothesis:
Short sellers are informed traders. When short selling activity
as a fraction of total volume spikes unusually high on a stock,
it signals bearish conviction. However, when this ratio becomes
extremely elevated and sustained, it creates a short squeeze
setup — presenting a contrarian long opportunity.

What I Found:
The core signal I built was a cross-exchange short ratio:

(svol_BZX + svol_BYX + svol_EDGA + svol_EDGX) /
(totalvol_BZX + totalvol_BYX + totalvol_EDGA + totalvol_EDGX)

Key observations:
1. Using raw short volume without normalization creates spikes
for large-cap stocks — group_rank or group_neutralize is
essential as the community documentation suggests.
2. Smoothing the ratio with ts_decay_linear(ratio, 5)
significantly improves fitness by reducing unnecessary
turnover.
3. Cross-exchange aggregation produces a cleaner signal than
single-exchange data alone.

Alpha Ideas I Am Testing:
- Short ratio reversal: fade extreme short selling
(contrarian approach)
- Short ratio momentum: follow informed short sellers
(momentum approach)
- Cross-exchange divergence: when one exchange shows more
short activity than others — potential informed trading signal

Question For The Community:
Has anyone found meaningful differences between the four
exchanges (BZX, BYX, EDGA, EDGX) in terms of which one
carries more informed short selling signal? I am curious
whether EDGX divergence from BZX produces a stronger alpha
than using aggregated da
- [code_template] `ts_decay_linear(ratio, 5)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
