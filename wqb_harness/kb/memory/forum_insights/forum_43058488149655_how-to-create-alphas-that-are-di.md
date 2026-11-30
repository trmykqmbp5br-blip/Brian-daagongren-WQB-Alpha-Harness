---
title: "HOW TO CREATE ALPHAS THAT ARE DIFFERENT, MEANINGFUL, AND STILL PERFORM WELL"
type: forum_insight
permalink: memory/forum_insights/forum_43058488149655_how-to-create-alphas-that-are-di
item_id: 43058488149655
votes: 0
tags: [forum, low_sharpe]
---

# HOW TO CREATE ALPHAS THAT ARE DIFFERENT, MEANINGFUL, AND STILL PERFORM WELL

## Observations
- [summary] HOW TO CREATE ALPHAS THAT ARE DIFFERENT, MEANINGFUL, AND STILL PERFORM WELL

One of the biggest challenges many quants face every day is this:

“How do I create an alpha that is genuinely different, economically meaningful, and still performs well?”

Sometimes we have many alphas, but when we look closely, they are almost doing the same thing. We only change the operator, lookback period, or datafield and hope the metrics will improve.

But this can become a trap.

1. START WITH THE IDEA, NOT THE OPERATOR

Before writing the expression, ask yourself:

What market behavior am I trying to capture?

For example, instead of starting with:

`ts_rank(field, 100)`

start with an idea such as:

“Companies with improving analyst expectations may continue to outperform because the market takes time to fully react to new information.”

Now you have a reason for choosing your data.

2. CHOOSE DATA THAT SUPPORTS THE IDEA

Don't just pick a datafield because it produced a high Sharpe in another alpha.

Ask:

What does this datafield actually measure?

Why should it predict returns?

Is it measuring something different from my existing alphas?

Can I combine it with another datafield that captures a different aspect of the same idea?

This is where
datafield quality matters more than simply adding more datafields.

3. COMBINE DIFFERENT SOURCES OF INFORMATION

A strong alpha does not always need many datafields.

Instead, try combining signals that complement each other.

For example:

Analyst information + valuation

or

Momentum + fundamental quality

or

Earnings expectations + price behavior
- [code_template] `ts_rank(field, 100)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[LOW_SHARPE]]
