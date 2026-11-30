---
title: "[Alpha Idea] ROE DuPont Framework"
type: forum_insight
permalink: memory/forum_insights/forum_35129838526999_-alpha-idea-roe-dupont-framewor
item_id: 35129838526999
votes: 0
tags: [forum, high_turnover, low_margin]
---

# [Alpha Idea] ROE DuPont Framework

## Observations
- [summary] Instead of looking at the basic formula
ROE = Net Income / Shareholder's Equity
, the DuPont identity breaks ROE down into its
three core drivers
:

`ROE = (Net Profit Margin) * (Asset Turnover) * (Equity Multiplier)`

Each component tells a distinct story about the business:

Net Profit Margin (Profitability):
How well does the company manage costs and pricing? This is
profit efficiency

Asset Turnover (Efficiency):
How effectively does the company use its assets to generate revenue? This is
operational efficiency

Equity Multiplier (Leverage):
How much debt is the company using to finance its assets? This is the
source of risk

The Core Insight:
Two companies can have the same 20% ROE. Company A achieves this through high margins and efficient operations (a sustainable business model). Company B achieves it by leveraging its equity 5-to-1 (a ticking time bomb). A simple ROE factor treats them as identical.

Alpha Logic: Building a "Quality ROE" Score

`# 1. Profitability Factor: Prioritize companies with high net profit margins. profit_margin = fundamentals['net_income'] / fundamentals['revenue'] profitability_factor = rank(profit_margin) # 2. Efficiency Factor: Prioritize companies with high asset turnover. asset_turnover = fundamentals['revenue'] / fundamentals['total_assets'] efficiency_factor = rank(asset_turnover) # 3. Leverage Factor: Prioritize companies with LOW financial leverage. # The negative sign here is the most crucial part of this logic! debt_to_equity = fundamentals['debt_to_equity'] leverage_factor = rank(-debt_to_equity)`

In conclusion, stop using ROE as a "black box." Deconstructing it with the DuPont analy
- [code_template] `rank(profit_margin)`
- [code_template] `rank(asset_turnover)`
- [code_template] `rank(-debt_to_equity)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
