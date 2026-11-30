---
title: "[BRAIN TIPS] Demystifying Simulation Settings: NaN Handling"
type: forum_insight
permalink: memory/forum_insights/forum_17518270719511_-brain-tips-demystifying-simula
item_id: 17518270719511
votes: 0
tags: [forum, high_turnover, low_sharpe, concentrated_weight]
---

# [BRAIN TIPS] Demystifying Simulation Settings: NaN Handling

## Observations
- [summary] What is NaN?

NaN, or 'Not a Number', indicates results of invalid operations (like division by zero) or missing data. For instance, earnings news data might not be available between quarterly announcements. If a stock's input data on a specific date is NaN, the simulation doesn't allocate any weights to the stock.

This is different from an Alpha value of 0, which may become non-zero after backend operations like decay and neutralization, and result in the simulation allocating weight to that stock.

Why is NaN important?

When a stock’s value within an Alpha is NaN, the stock won't get any weight, reducing your coverage, capturing less trading opportunities and potentially lowering your Alpha's Sharpe ratio.

Fluctuating NaN data can also cause unnecessary or unexpected volatility and higher turnover in your simulations. For example, you may allocate 0.2 weight to a stock on Day 1, then no weights on Day 2 when data is NaN, and 0.2 weight again on Day 3 when data is available again.

What does NaN Handling do?

When NaN Handling is 'Off' (default setting): The NaNs in the input data for all stocks are preserved, and you will need to manually address NaNs in your Alpha expression

When
NaN Handling = “On”
, NaN values are handled based on operator type.

For time series operators, if input data = NaN, then Alpha value = 0.

For group operators, if input data = NaN, then Alpha value = group value.

For example, for the expression group_max(sales, industry), if sales = NaN for a stock, then Alpha value = maximum value of sales for the stock’s industry. For more examples, check out the Learn article:
How to choose the Simulation Settings
- [code_template] `group_max(sales, industry)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
