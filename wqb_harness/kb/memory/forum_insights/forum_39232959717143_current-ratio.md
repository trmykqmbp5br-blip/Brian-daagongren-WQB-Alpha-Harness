---
title: "current ratio"
type: forum_insight
permalink: memory/forum_insights/forum_39232959717143_current-ratio
item_id: 39232959717143
votes: 0
tags: [forum, concentrated_weight]
---

# current ratio

## Observations
- [summary] // Current ratio
let ratio_current = fnd6_fopo / debt_lt;

// Prior ratio (e.g., last quarter or last year)
let ratio_prior = fnd6_fopo_lag / debt_lt_lag;

// Trend (growth in ratio)
let ratio_trend = (ratio_current / ratio_prior) - 1.0;

// Composite score with weights
let w1 = 0.7; // emphasize current strength
let w2 = 0.3; // emphasize improvement trend

let composite_score = (w1 * ratio_current) + (w2 * ratio_trend);

// Rank companies by composite score
rank(composite_score)
- [code_template] `rank(composite_score)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[CONCENTRATED_WEIGHT]]
