---
title: "World Quant Research"
type: forum_insight
permalink: memory/forum_insights/forum_37936325627031_world-quant-research
item_id: 37936325627031
votes: 0
tags: [forum, high_turnover, low_fitness, low_sharpe, low_sub_universe_sharpe, concentrated_weight]
---

# World Quant Research

## Observations
- [summary] -An alpha is a mathematical formula or model that tries to predict the future movement of a financial asset. It gives a signal whether to buy or sell in an aim to make profit. e.g High Returns might be a good signal to buy.
-You create an alpha using datafields (like price, volume, earnings) and combine them with mathematical operators like rank, delta, decay_linear, etc. on the BRAIN platform.
-An alpha idea: Comparing companies with high Net Income and low Capital Expenditures.
-Idea: Companies that make more money and spend less might perform better.
-Example of an alpha - liabilities/assets
-You can create an alpha that ranks stocks based on their Liabilities to Assets ratio:
rank(liabilities / assets)
Idea is: the lower the ratio, the safer the company, so you might want to buy those.
Correcting fails like fitness or sharpness you can improve by adjusting:
Decay – gives more weight to recent data
Neutralization – removes effects of industry or market cap.
Subuniverse – filters to specific groups like top 500 liquid stocks
Example: if sharpness is low, you can try adjusting decay or neutralize to sector.
Turnover means how often the positions in the portfolio change.
High turnover = trading frequently
Low turnover = stable positions
On BRAIN, it's better to keep it below 0.5 for better stability.
-Limits:
Correlation must be under 0.7 (avoid duplicates)
Sharpe should be over 1.25 (for stable returns)
Fitness should be above 1.0 (overall performance score)
A dataset is a group of related data, like price data, financial statements, etc.
A datafield is a single variable from a dataset.
Example: “close” (closing price), “net_income”, or “volume”
Operators are functions used to process data fields and create logic in your alpha.
Example: rank(x) – arranges values from low to high. A higher rank means stronger signal.

Sharpe should be above 1.25
Fitness should be above 1.0
Self correlation should be&lt;(less than) 0.7
Turnover should be between 1% &amp; 70%.
- [code_template] `rank(liabilities / assets)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
