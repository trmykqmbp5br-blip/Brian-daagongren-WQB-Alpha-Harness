---
title: "What Is an Alpha? A Beginner's Guide to Your First Signal"
type: forum_insight
permalink: memory/forum_insights/forum_43314436043031_what-is-an-alpha-a-beginner-s-g
item_id: 43314436043031
votes: 0
tags: [forum, general]
---

# What Is an Alpha? A Beginner's Guide to Your First Signal

## Observations
- [summary] Are you new to WorldQuant BRAIN and wondering what an alpha actually is?

An
alpha is a mathematical expression designed to identify a potential relationship between market data and future stock returns.
It is not simply a prediction that a stock will go up. It is a systematic way of ranking or scoring stocks based on a hypothesis.

For example, suppose you believe that stocks with strong recent momentum may continue performing well. You could express that idea using a momentum-related dataset and an operator such as
`ts_rank`

A simple example:

`ts_rank(close, 20)`

This ranks the current closing price relative to its recent history.

What does this teach us?

`close`
is the data field.

`20`
is the lookback window.

`ts_rank`
is the operator that transforms the data.

The resulting value can help identify stocks with stronger or weaker recent price behavior.

However, a good alpha is not just about having a clever formula. You should also ask:

What market behavior am I trying to capture?

Why might this relationship exist?

Is the signal consistent across different periods?

Does it remain useful after accounting for risk and trading costs?

Beginner challenge:
Write one alpha using a single dataset and one operator. Then explain, in your own words, what market idea it represents.

Start simple. Understanding one expression deeply is better than copying ten expressions you do not understand.
- [code_template] `ts_rank(close, 20)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
