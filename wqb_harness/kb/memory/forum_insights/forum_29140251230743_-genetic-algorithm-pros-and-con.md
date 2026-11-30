---
title: "[GENETIC ALGORITHM: PROS AND CONS]"
type: forum_insight
permalink: memory/forum_insights/forum_29140251230743_-genetic-algorithm-pros-and-con
item_id: 29140251230743
votes: 0
tags: [forum, general]
---

# [GENETIC ALGORITHM: PROS AND CONS]

## Observations
- [summary] Searching and making alphas is a hard task due to the huge searching space. Just imagine we have 2 data, open and close, and 2 operators and 2 functions: *, /, ts_rank(), ts_delta(), without any limitation about number of operators, we could create infinite number of alphas (open/close, ts_rank(open/close)*ts_delta(open),….).

Using optimization algorithm to help to search alphas is one among various way of making alphas. Genetic algorithms (GAs) is one of those algorithms. GA can be effective in optimizing search spaces that are highly fragmented, characterized by many local optima and a complex, non-linear relationship between variables.

How GAs work in fragmented search spaces:

Exploration and Exploitation: GAs excel at blancing exploration (searching new areas of the search space) and exploitation (refining promising solutions). This is crucial in fragmented landscapes, as it prevents getting stuck in local optima.

Population-based: GAs operate on a population of potential solutions. This diversity allows them to explore different regions of the search space simultaneously, increasing the likelihood of finding the global optimum.

Adaptive Mechanisms: Techniques like crossover and mutation enable GAs to adapt to the changing landscape. Crossover combines parts of good solutions to create new ones, while mutation introduces random changes, potentially leading to breakthroughs in unexplored areas.

So what is the Pros and Cons of using GAs for fragmented search spaces:

Pros:

Robustness: GAs can handle complex, non-linear, and noisy problems effectively, especially with textual inputs.

Global Optimization: They have a good chance of finding the global optimum or a near-optimal solution, even in highly fragmented spaces.

Parallel Processing: GAs can be easily parallelized, making them suitable for high-performance computing.

Flexibility: They can be adapted to
- [code_template] `ts_rank(), ts_delta(), without any limitation about number of operators, we could create infinite number of alphas (open/close, ts_rank(open/close)`
- [code_template] `ts_delta(open),….)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
