---
title: "Propose a Combined Alpha Idea but need to be refined, Open to Discussion"
type: forum_insight
permalink: memory/forum_insights/forum_25379058770327_propose-a-combined-alpha-idea-bu
item_id: 25379058770327
votes: 0
tags: [forum, general]
---

# Propose a Combined Alpha Idea but need to be refined, Open to Discussion

## Observations
- [summary] Propose an alpha idea but need to be refined :)

Alpha Idea:
trade based on momentum with volume and volatility filters. This alpha strategy aims to identify securities that are showing strong momentum with supporting volume, which can act as a confirmation of the trend. The idea is that an increase in price accompanied by higher volume is a stronger signal of continued momentum compared to price movements on low volume.

MoS= (close - ts_delay(close, 20)) / ts_delay(close, 20)

VoS = volume / adv20 - 1

Alpha = MoS * VoS

Momentum Score (MoS)
: Calculate the momentum as the percentage change in closing price over the past 20 days.

Volume Score (VoS)
:Normalize the current volume against the 20-day average volume to see if recent activity is higher than usual.

Combined Alpha Score
:Multiply the momentum score by the volume score to integrate both price change and trading volume into the alpha. The rationale here is that significant price changes on high volume are more indicative of sustainable movements.

Reversed Edition of this Alpha and Rationale:
securities that are showing strong momentum with supporting volume, might experience decrease in price with lower momentum due to market-neutral forces.

MoS= (close - ts_delay(close, 20)) / ts_delay(close, 20)

VoS = volume / adv20 - 1

Alpha = -MoS * VoS

// here I add negative sign to reverse the trade
- [code_template] `ts_delay(close, 20)) / ts_delay(close, 20)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
