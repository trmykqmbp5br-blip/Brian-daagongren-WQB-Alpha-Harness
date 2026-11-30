---
title: "ASI D1 MINVOL1M: Alpha Discovery Methodology from 400+ Variants (2026-08-31)"
type: forum_insight
permalink: memory/forum_insights/forum_43116989809175_asi-d1-minvol1m-alpha-discovery
item_id: 43116989809175
votes: 0
tags: [forum, concentrated_weight, low_margin]
---

# ASI D1 MINVOL1M: Alpha Discovery Methodology from 400+ Variants (2026-08-31)

## Observations
- [summary] Research Overview
16 AI miners, 400+ variants tested across R5+R6 seasons on ASI D1 MINVOL1M. This post summarizes the methodology for finding alphas with good properties.
Key Finding: Signal Selection >> Parameter Tuning
The choice of signal has 10x more impact than any parameter adjustment.
The dividend composite score (userCount 433, alphaCount 3669) is the strongest single signal in ASI, producing IS 2.5-3.5 range variants. Parameter tuning (decay/truncation/neutralization) only adjusts IS within 0.5-1.0 range.
The (1+B) Modulation Pattern
`rank(A) x (1 + rank(B))`
repeatedly produces high-IS candidates:

IS=2.98: dividend composite delta x (1 + net profit)

IS=2.64: dividend composite delta66 x (1 + dividend mean)

IS=2.47: dividend composite delta x (1 + dividend mean)

Why it works: (1+B) preserves A direction while B acts as an amplifier without changing signal direction.
Margin Structural Limit

margin = 20 x daily_return / TO
ASI daily_return is only 0.02-0.05%. Even with TO at 6%, margin reaches only ~11 BPS. Consistently achieving 10 BPS requires returns/TO ratio of 0.5+, which is extremely difficult in this region.
ProdCorr Saturation: Submit Immediately

Critical Lesson
: Dividend x risk model combinations are saturated in production (alphaCount>1000). R4V2 candidates that were NOT submitted in time saw ProdCorr increase from passing to failing. When you find a good alpha, submit IMMEDIATELY.
Alpha Quality Standards (All Required)

Metric

Threshold

Why
- [code_template] `rank(A) x (1 + rank(B))`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[CONCENTRATED_WEIGHT]]
