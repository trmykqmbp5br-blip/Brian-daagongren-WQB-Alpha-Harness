---
title: "A field with regionCoverage = 4 still killed my whole RA batch - here's the one-sim check I run now"
type: forum_insight
permalink: memory/forum_insights/forum_43897926150423_a-field-with-regioncoverage-4
item_id: 43897926150423
votes: 0
tags: [forum, concentrated_weight]
---

# A field with regionCoverage = 4 still killed my whole RA batch - here's the one-sim check I run now

## Observations
- [summary] I lost a whole RA batch to this last week, so writing it up in case it saves someone the same run.

If you build Region-Agnostic alphas you probably screen fields by
`regionCoverage`
on the
`region=ALL`
view and keep the 4s. I do too. It's a good filter. But it isn't a guarantee, and when it's wrong it takes down the
whole
batch, not just one child:

`Region agnostic simulations must have more than one regions`

It had happened twice, so I ran a minimal probe on three fields I was about to build on. The probe is just the field plus a plain reversal leg and nothing else, so nothing else can be blamed for the failure:

`ts_zscore(rank(ts_backfill(F, 90)) + 0.5*rank(-ts_rank(returns, 120)), 252)`

Settings: REGION_AGNOSTIC, region ALL, universe LARGE, delay 1, decay 5, SLOW, truncation 0.08.

All three report
`regionCoverage = 4`
. I queried them one at a time with
`search=`
, so pagination wasn't hiding anything:

field

regionCoverage

coverage

probe

anl15_gr_cal_fy0_total

4

0.820

COMPLETE

qfl_cassie_qes_alter_extreme_insolvency_stress_1y

4

0.844

ERROR

mdl138_pdi4_sale

4

0.813

ERROR

Same regionCoverage, similar coverage, opposite outcomes.

To be fair to the filter, it is usually right — I probed 12 other fields reading 4 and all 12 went through. It's the exception that's expensive, and the check is cheap enough that I don't see a reason to gamble on it any more.

So now every field gets one isolation sim before it goes into a batch. If it's going to fail it fails immediately — the platform rejects it before simulating — so a bad field costs almost nothing and a good one cost
- [code_template] `ts_zscore(rank(ts_backfill(F, 90)) + 0.5*rank(-ts_rank(returns, 120)), 252)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[CONCENTRATED_WEIGHT]]
