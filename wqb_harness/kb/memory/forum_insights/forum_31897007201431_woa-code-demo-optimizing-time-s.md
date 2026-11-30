---
title: "WOA Code Demo: Optimizing Time-Series Window Like a Whale"
type: forum_insight
permalink: memory/forum_insights/forum_31897007201431_woa-code-demo-optimizing-time-s
item_id: 31897007201431
votes: 0
tags: [forum, low_fitness]
---

# WOA Code Demo: Optimizing Time-Series Window Like a Whale

## Observations
- [summary] As a follow-up to my previous post on
Whale Optimization (see here:
https://support.worldquantbrain.com/hc/en-us/community/posts/31897002447255-Using-Whale-Optimization-to-Tune-Time-Series-Arguments-A-Double-Edged-Sword
)
, here’s a simple implementation I’ve used to optimize the time window for time-series operators like
`ts_delta(close, X)`

This code searches for the best
`X`
(e.g., 20–300) that maximizes a fitness function (here, simplified for demo):

`import numpy as np

# Sample fitness function: replace this with actual alpha evaluation
def fitness_function(window):
# Dummy logic for demonstration: replace with actual backtest score
return -np.abs(window - 120) + np.random.normal(0, 1) # max at window=120

def whale_optimization(num_whales=10, max_iter=20, lb=20, ub=300):
whales = np.random.uniform(lb, ub, num_whales)
best_whale = whales[0]
best_score = fitness_function(best_whale)

for t in range(max_iter):
a = 2 - t * (2 / max_iter)
for i in range(num_whales):
r = np.random.rand()
A = 2 * a * r - a
C = 2 * r
p = np.random.rand()
l = np.random.uniform(-1, 1)

if p < 0.5:
if abs(A) < 1:
D = abs(C * best_whale - whales[i])
whales[i] = best_whale - A * D
else:
rand_whale = whales[np.random.randint(num_whales)]
D = abs(C * rand_whale - whales[i])
whales[i] = rand_whale - A * D
else:
distance = abs(best_whale - whales[i])
whales[i] = distance * np.exp(1 * l) * np.cos(2 * np.pi * l) + best_whale

# Keep whales in bounds`
- [code_template] `ts_delta(close, X)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[LOW_FITNESS]]
