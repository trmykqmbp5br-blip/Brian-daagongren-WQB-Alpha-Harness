---
title: "[Alpha Template] Time-Series Sentiment Comparison Template"
type: forum_insight
permalink: memory/forum_insights/forum_24756474790551_-alpha-template-time-series-sen
item_id: 24756474790551
votes: 0
tags: [forum, general]
---

# [Alpha Template] Time-Series Sentiment Comparison Template

## Observations
- [summary] Hi Community,

Below is a template for sentiment related data:

<
time_series_operator>
(<positive_sentiment> - <negative_sentiment>, days)

Hypothesis: If a net sentiment of a company compared to earlier is positive, the stock price may increase.

Implementation:

Simply choose time series operators on net sentiment value.

Use reasonable day parameter, such as week(5 days), month(20 days), quarter(60 days) or year(250 days).

Sentiment Model
and
Neutralization
to improve Alpha.

Besides this simple implementation, you may want to expand this into a more complicated format, for example:

positive_sentiment = rank(<backfill_op>(<positive_sentiment, days));

negative_sentiment = rank(<backfill_op>(<negative_sentiment, days));

sentiment_difference = <compare_op>(positive_sentiment, negative_sentiment):

<time_series_operator>(sentiment_difference, days)

Implementation:

<backfill_op>: Since sentiment data usually has low coverage, it's better to backfill the data with ts_backfill or to_nan to achieve higher coverage.

Rank: this template uses the rank operator on the backfill sentiment, this ensures the distribution of the data is under a familiar range. This step also remove some noise from the raw data.

<compare_op>: Besides the origin
- [code_template] `rank(<backfill_op>(<positive_sentiment, days))`
- [code_template] `rank(<backfill_op>(<negative_sentiment, days))`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
