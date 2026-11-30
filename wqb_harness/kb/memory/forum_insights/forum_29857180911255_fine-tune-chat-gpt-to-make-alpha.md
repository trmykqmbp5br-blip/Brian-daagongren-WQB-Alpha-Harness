---
title: "FINE TUNE CHAT GPT TO MAKE ALPHAS FORMULAS"
type: forum_insight
permalink: memory/forum_insights/forum_29857180911255_fine-tune-chat-gpt-to-make-alpha
item_id: 29857180911255
votes: 0
tags: [forum, general]
---

# FINE TUNE CHAT GPT TO MAKE ALPHAS FORMULAS

## Observations
- [summary] Steps to fine-tune chat GPT - From idea to formulas:

Step 1: Format Your Training Data

To fine-tune the model, you need to prepare a
JSONL file
where each example contains:

A
user query
(giving an idea).

The
AI’s response
(returning an alpha formula).

Example Training Data (JSONL Format)

`{"messages": [
{"role": "system", "content": "You are a quantitative researcher trained to generate alpha formulas based on trading ideas."},
{"role": "user", "content": "Stocks that decline sharply tend to bounce back. Generate an alpha formula."},
{"role": "assistant", "content": "-ts_delta(close,5)"}
]}
{"messages": [
{"role": "user", "content": "Momentum strategy: assets with positive past returns tend to continue rising."},
{"role": "assistant", "content": "ts_rank(ts_delta(close,10),20)"}
]}
{"messages": [
{"role": "user", "content": "Stocks with increasing volume and price gain tend to continue moving up. Generate an alpha formula."},
{"role": "assistant", "content": "rank(ts_delta(close,5) * ts_delta(volume,5))"}
]}
{"messages": [
{"role": "user", "content": "Stocks that outperform their sector are likely to keep doing well. Generate an alpha formula."},
{"role": "assistant", "content": "rank(close / sector_mean(close))"}
]}
{"messages": [
{"role": "user", "content": "Stocks with high volatility tend to revert to their mean. Generate an alpha formula."},
{"role": "assistant", "content": "-ts_rank(stddev(close,10),20)"}
]}`

Step 2: Upload the Training Data

Visit the OpenAI Fine-Tuning Interface
:
OpenAI Fine-Tuning Dashboard

Go to Fine-Tuning Section

Upload Your JSONL File
.<
- [code_template] `ts_delta(close,5)`
- [code_template] `ts_rank(ts_delta(close,10),20)`
- [code_template] `rank(ts_delta(close,5) * ts_delta(volume,5))`
- [code_template] `rank(close / sector_mean(close))`
- [code_template] `ts_rank(stddev(close,10),20)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
