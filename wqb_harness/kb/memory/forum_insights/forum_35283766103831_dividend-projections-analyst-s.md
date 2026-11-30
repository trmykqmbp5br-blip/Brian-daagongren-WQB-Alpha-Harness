---
title: "Dividend Projections × Analyst Sentiment × Price Trend — New Alpha Ideas"
type: forum_insight
permalink: memory/forum_insights/forum_35283766103831_dividend-projections-analyst-s
item_id: 35283766103831
votes: 0
tags: [forum, general]
---

# Dividend Projections × Analyst Sentiment × Price Trend — New Alpha Ideas

## Observations
- [summary] I’ve been exploring signals that blend long-horizon fundamentals with analyst sentiment and liquidity adjustments, and then tie them to price trend structure. A few highlights: Dividend + Sentiment (liquidity-scaled): ts_rank(star_val_dividend_projection_fy14,80) combined with analyst sentiment scaled by liquidity (anlystsn/adv20 or anlystsn*adv20).

Neutralized at subindustry level to avoid group tilts.

The idea: identify names with strong long-term dividend expectations that also have analyst support adjusted for trading activity. Sentiment × Regression Trend: rank(anlystsn/adv20) × rank(ts_regression(close, ts_delay(close,10), 500, rettype=2)) Standardized within industry.

The regression (R² over 500 periods) is acting like a trend stability filter, so sentiment only matters when price dynamics back it up.

These constructions feel like they are tilting toward quality yield growers with analyst backing, and momentum names where sentiment + stable trends line up.

Thus I'm; Curious to hear your takes:

Do you think scaling analyst sentiment by liquidity (/adv20 vs *adv20) better captures information flow? For the regression piece, does using rettype=2 (R²) add stability, or is it filtering away too much signal compared to slope? Would neutralizing at industry vs subindustry change risk balance significantly here?
- [code_template] `ts_rank(star_val_dividend_projection_fy14,80) combined with analyst sentiment scaled by liquidity (anlystsn/adv20 or anlystsn*adv20)`
- [code_template] `rank(anlystsn/adv20) × rank(ts_regression(close, ts_delay(close,10), 500, rettype=2))`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
