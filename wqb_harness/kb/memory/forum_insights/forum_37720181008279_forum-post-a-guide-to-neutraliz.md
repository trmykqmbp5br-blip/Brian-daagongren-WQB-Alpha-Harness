---
title: "Forum Post: A Guide to Neutralization"
type: forum_insight
permalink: memory/forum_insights/forum_37720181008279_forum-post-a-guide-to-neutraliz
item_id: 37720181008279
votes: 0
tags: [forum, concentrated_weight]
---

# Forum Post: A Guide to Neutralization

## Observations
- [summary] What is Neutralization?

In the context of BRAIN research, neutralization is the process of transforming a raw signal (e.g., rank(cap)) into a market-neutral Alpha. An Alpha is considered market-neutral when the total capital allocated to long positions equals the total capital allocated to short positions on any given day. This ensures the technique's returns are as unaffected by the general performance of the reference market as possible.

The Core Neutralization Process

While there are several ways to neutralize an Alpha, the underlying mechanics on BRAIN are the same for all of them. The Platform takes a raw signal and processes it to ensure the resulting portfolio weights are balanced.

There are five main steps to get from raw data (such as market cap) to the final PnL, as illustrated below:

Figure 1: Neutralization process steps on BRAIN

Let's walk through a concrete example using a small universe of 10 stocks and the alpha expression rank(cap).

Figure 2: Steps in neutralization process, from raw data to PnL chart

As you can see, the process is:

Any operators are applied to the original data.

The mean of all resulting values is subtracted from each individual value to achieve market-neutrality.

The weights are normalized by dividing each one by the sum of all absolute weights.

These final weights are applied to the portfolio, ensuring that the long and short exposures are always exactly half of the total portfolio size.

Standard Group Neutralizations

BRAIN offers several built-in levels of neutralization, each seek to protect your Alpha from different
- [code_template] `rank(cap))`
- [code_template] `rank(cap)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[CONCENTRATED_WEIGHT]]
