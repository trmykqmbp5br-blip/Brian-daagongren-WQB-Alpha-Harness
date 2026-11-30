---
title: "HOW BASIC OPERATORS WORKS FOLLOW TO GRAND MASTER LEVEL PART 1/10"
type: forum_insight
permalink: memory/forum_insights/forum_43363567976215_how-basic-operators-works-follow
item_id: 43363567976215
votes: 0
tags: [forum, concentrated_weight]
---

# HOW BASIC OPERATORS WORKS FOLLOW TO GRAND MASTER LEVEL PART 1/10

## Observations
- [summary] STEP SUM & INDNEUTRALIZE OPERATORS

IDEA:

The Idea that has to driven by the volume data, A large current volume compared with average volume over the past month or quarter implies a bullish sentiment about the stock, therefore; the trader might want to go long on that stock

HYPOTHESIS:
Large current volume implies a bullish sentiment about the stock.

ALPHA IDEA EXPRESSION:
Sum Operator and The Indneutralize Operator

ALPHA 1
:
group_neutralize(volume/(ts_sum(volume,60)/60), sector)

INTERPRETATION:
The sum operator sums the value in the vector ‘x’ for the past ‘n’ days

Note:

The parameter ‘n’ that we input to the sum operator must be less than <512.

SIMULATION SETTINGS

REGION

UNIVERSE

USA

TOP3000

DELAY

DECAY

1

6

MAX STOCK WEIGHT

NEUTRALIZATION

0.1

Subindustry

LOCKBACK DAYS

256

In Alpha 1 above all values are positives, but the Alpha is neutralized over the sector using the indneutralize operator. This leads to going long on the stocks with Alpha values higher than the sector average and going short on the stock
- [code_template] `group_neutralize(volume/(ts_sum(volume,60)/60), sector)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[CONCENTRATED_WEIGHT]]
