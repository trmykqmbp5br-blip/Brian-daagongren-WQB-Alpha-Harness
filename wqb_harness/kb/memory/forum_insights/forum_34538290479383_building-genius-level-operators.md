---
title: "Building Genius-Level Operators from Base Operators - ts_returns"
type: forum_insight
permalink: memory/forum_insights/forum_34538290479383_building-genius-level-operators
item_id: 34538290479383
votes: 0
tags: [forum, general]
---

# Building Genius-Level Operators from Base Operators - ts_returns

## Observations
- [summary] In this series, we learn how to construct advanced Genius-level operators using only base operators. This way, you can still implement powerful ideas even without direct access to higher-level functionality.

🔹 Today’s focus (Fifth Operator in the Series): ts_returns
The ts_returns operator is used to calculate returns of a time series over a rolling window. It measures the relative change of a value compared to its past value (delayed by d steps).

It can be defined in two modes:
Mode 1 – Simple Return:

ts_returns (x, d, mode = 1) = (x – ts_delay(x, d )) / ts_delay(x, d)

This calculates the percentage change relative to the delayed value.

Mode 2 – Symmetric Return :

ts_returns (x, d, mode = 2) = (x – ts_delay(x, d )) / ((x + ts_delay(x, d))/2)

By combining basic operators (-, /, +, and ts_delay), you can easily construct ts_returns. This operator is essential for measuring growth, momentum, and performance trends in time-series data.

Stay tuned—this is the fifth operator in the series. More Genius-level operator breakdowns are coming soon. Keep experimenting and happy learning!
- [code_template] `ts_returns (x, d, mode = 1) = (x – ts_delay(x, d )) / ts_delay(x, d)`
- [code_template] `ts_returns (x, d, mode = 2) = (x – ts_delay(x, d )) / ((x + ts_delay(x, d))/2)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
