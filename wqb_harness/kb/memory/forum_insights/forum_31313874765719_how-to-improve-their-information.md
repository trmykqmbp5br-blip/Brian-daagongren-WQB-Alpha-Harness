---
title: "how to improve their Information Score (IS) Ladder."
type: forum_insight
permalink: memory/forum_insights/forum_31313874765719_how-to-improve-their-information
item_id: 31313874765719
votes: 0
tags: [forum, general]
---

# how to improve their Information Score (IS) Ladder.

## Observations
- [summary] ✅ Ways to enhance Alpha and ascend the IS Ladder:
1. Denoise the Signal
Smooth noisy raw input using moving averages, rank transforms, or z-scores.

Shun using extremely short-term or highly reactive data – this tends not to generalize.

2. Prevent Overfitting
Backtests that perform wonderfully in one area but crash in another typically signal overfitting.

Implement cross-sectional logic rather than absolute thresholds.

Example: rank(open - close) * rank(volume) tends to be stronger than if close > open then

3. Normalize by Universe Use relative ranks within the universe (e.g., industry or region ranking).

This puts your alpha in better proportion relative to different regions' baseline activities.

4. Diversify Inputs

Integrate various kinds of signals

Price-based (momentum, mean re

Basic (if permitted) Don't depend upon one idea alone — blend decorrelated alpha drivers.
- [code_template] `rank(open - close) * rank(volume)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
