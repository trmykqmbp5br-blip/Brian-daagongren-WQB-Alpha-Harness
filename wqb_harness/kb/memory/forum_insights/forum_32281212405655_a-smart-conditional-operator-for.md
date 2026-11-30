---
title: "A Smart Conditional Operator for Trading"
type: forum_insight
permalink: memory/forum_insights/forum_32281212405655_a-smart-conditional-operator-for
item_id: 32281212405655
votes: 0
tags: [forum, general]
---

# A Smart Conditional Operator for Trading

## Observations
- [summary] ## 🧠 Concept: Like a **Switch + Fuse** System

The `trade_when(x, y, z)` function acts like a **logic gate** for trading signals:

- **Switch (`x`)**: When a condition is met, apply the new trading signal (`y`)

- **Fuse (`z`)**: If a danger condition is triggered, force an exit (set to `NaN`)

- **Otherwise**: Hold the previous position to avoid over-trading

🧩 Parameter Breakdown

### 1. `x`: **Trigger Condition**

> _When should the signal be updated?_

Example:

x = volume >= ts_sum(volume, 5) / 5

> “Trigger a new signal only when volume is above the 5-day average.”

2. `y`: **New Signal (Alpha)**

> _What signal to use if triggered?_

Example:

y = rank(-returns)

> “Short the stocks that have gained the most recently.”

3. `z`: **Exit Condition**

> _When to force an immediate exit?_

Example:

z = abs(returns) > 0.1

> “Exit if daily price move exceeds ±10%.”

🚦 Signal Logic (Like a Traffic Light)

| Condition          | Output Signal (`αₜ`)         | Meaning                          |

|--------------------|------------------------------|----------------------------------|

| `zₜ > 0`           | `NaN`                        | 🔴 Force exit                    |

| `xₜ > 0`      &nb
- [code_template] `trade_when(x, y, z)`
- [code_template] `ts_sum(volume, 5)`
- [code_template] `rank(-returns)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
