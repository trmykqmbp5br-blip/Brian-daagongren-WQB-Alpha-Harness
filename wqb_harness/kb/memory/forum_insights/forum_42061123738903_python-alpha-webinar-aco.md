---
title: "Python alpha官方webinar视频代码补档：ACO + Online alphas"
type: forum_insight
permalink: memory/forum_insights/forum_42061123738903_python-alpha-webinar-aco
item_id: 42061123738903
votes: 0
tags: [forum, low_sharpe]
---

# Python alpha官方webinar视频代码补档：ACO + Online alphas

## Observations
- [summary] Part 1：Ant Colony Optimization

ACO，全称 Ant Colony Optimization，蚁群优化，是一种启发式全局优化算法。它的核心思想是：在离散参数空间中，通过“信息素”机制不断调整搜索概率，使搜索过程逐步从随机探索转向对高收益区域的集中利用。

这里的 “蚁群” 不是交易策略本身，而是一个参数搜索器。它在帮你回答这种问题：

均值反转 Alpha 里，
`lookback`
用 5、10、21、63 还是 126？
winsorize 的上下界用
`0.01/0.99`
还是
`0.05/0.95`
？
哪些组合在 Brain 回测里表现更好？

它的流程大概是：

定义参数空间

`param_grid = {
'lookback': [5, 10, 21, 42, 63, 126],
'win_lo': [0.01, 0.02, 0.05],
'win_hi': [0.95, 0.98, 0.99],
}`

这些就是要搜索的候选参数。

给每个参数值初始化“信息素”
比如一开始：

`lookback=5 pheromone=1.0
lookback=10 pheromone=1.0
lookback=21 pheromone=1.0
...`

信息素越高，后面被抽中的概率越大。

每一代生成多个“蚂蚁”
每只蚂蚁其实就是一个参数组合，比如：

`{'lookback': 21, 'win_lo': 0.02, 'win_hi': 0.98}`

代码用
`pheromone.sample()`
按信息素权重随机抽参数。

拿这个参数组合跑一次 Brain 回测
核心在这里：

`result = simulate_params(params)`

`simulate_params`
会根据参数构造一个 alpha：

`raw = -np.nanmean(data.returns, axis=0)
raw = pasteurize(raw, data.universe[-1])
raw = winsorize(raw, lo=wlo, hi=whi)
return scale(neutralize(raw)).astype(np.float32)`

这其实是一个简单的
均值反转 Alpha
：最近收益越高，信号越偏空；最近收益越低，信号越偏多。

然后它跑回测，算：

`sharpe
returns
drawdown
pnl`

根据表现更新信息素
每一代结束后，它找出 Sharpe 最高的几个参数组合：

`top = sorted(results, key=lambda r: r['sharpe'], reverse=True)[:top_k]`

然后给这些组合里用到的参数值增加信息素：

`self.pheromone[(name, idx)] += score`

表现越好的参数组合，会让它用到的参数值以后更容易被抽中。

同时所有信息素都会衰减：

`self.pheromone[key] *= (1.0 - evaporation_rate)`

这叫
- [code_template] `winsorize(raw, lo=wlo, hi=whi)`
- [code_template] `scale(neutralize(raw)).astype(np.float32)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[LOW_SHARPE]]
