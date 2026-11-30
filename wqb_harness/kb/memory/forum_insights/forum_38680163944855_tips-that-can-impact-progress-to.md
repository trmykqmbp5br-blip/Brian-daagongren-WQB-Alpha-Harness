---
title: "Tips that can impact progress to any genius level"
type: forum_insight
permalink: memory/forum_insights/forum_38680163944855_tips-that-can-impact-progress-to
item_id: 38680163944855
votes: 0
tags: [forum, low_margin]
---

# Tips that can impact progress to any genius level

## Observations
- [summary] To make a process smart work and persistence is required.

Lets dive deep in tips that i used to move from gold level to expert level within one month of understanding what is needed.

Navigating through all my datasets, identify datafields with high coverage , >60%.

Identifying what are the new datafields that i have not used and have higher coverage.

Navigating through all my operators, learn their format and what realistic lookback days work best.

Combining new datafields with some new operators.

Coming up with new models from my pool daily. In my models i considered several metrics of which were my target. e.g

A model should have one or two datafieldsMy datafield per alpha shall be as low as 2

A model should have five , four or less operators. This reduce operator per alpha which is also a measure seem considered in level. Most masters and grandmaster have low as 3 operators per alpha.

A model should have a sharp greater than 2 on IS,TRAIN and TEST for regular and super should be 3.

Avoid overfitting, ensuring my sharp on IS,TEST and TRAIN are somehow similar.

Low correlations

The ration between returns and drawdown shall be greater tha 2

A model should have higher margin above 10%

Focusing on quality over quantity

My daily models should be total different.

My models should atleats cover four regions.

On super alpha i came up with some combos that definately have masive impact on my alphas. here are some

days_from_last_change(ts_min(combo_a(alpha, nlength=40, mode='algo4'),100))

stats=generate_stats(alpha);

innerCorr=self_corr(stats.returns,81);

ic=max(innerCorr==1.0,nan,innerCorr);

maxCorr=reduce_norm(i
- [code_template] `ts_min(combo_a(alpha, nlength=40, mode='algo4'),100))`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[LOW_MARGIN]]
