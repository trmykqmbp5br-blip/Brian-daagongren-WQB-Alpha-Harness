---
title: "全自动AI挖Alpha是个伪命题——我为什么放弃了agentic workflow"
type: forum_insight
permalink: memory/forum_insights/forum_39514640907671_-ai-alpha-agentic
item_id: 39514640907671
votes: 0
tags: [forum, general]
---

# 全自动AI挖Alpha是个伪命题——我为什么放弃了agentic workflow

## Observations
- [summary] 先说我的背景：我是做软件工程出身，Claude Code SDK、LangGraph、AutoGen 这些框架我都用过。三个月前我花了整整两周搭了一个全自动 AI Agent——从数据集选择到因子生成到回测到筛选到提交，全程无人干预。

运行了一个月，结果让我彻底清醒。

数据

全自动模式下，跑了 400+ 轮，消耗了约 200 美元 token

最终提交成功：3 个

同期我手动半自动模式提交：11 个

全自动为什么不行？

原因一：AI 的"遗忘"问题

Agent 在一轮循环中学到的经验，下一轮全忘了。它不记得"上次 ts_delta(close, 5) 已经被 prod corr 挡了"，所以会反复生成类似的表达式。

你可以加 memory 模块，但一旦 memory 变多，context 就变长，AI 的注意力反而更分散。

原因二：错误累积

全自动链条中，每一步都有一定概率犯错。假设每步准确率 90%，五步串联下来准确率就只剩 59%。人在中间卡一刀，可以在关键节点把错误斩断；全自动就只能一路滑到底。

原因三：缺乏"审美"

经验丰富的研究员看一眼 PnL 曲线就知道这个因子"对不对"。那种最后两年突然起飞的，那种波动巨大的，那种明显过拟合在某个事件上的——这些 AI 判断不了。

我现在的做法

回到了"人决策 + AI执行"的模式：

AI 负责：批量生成、语法检查、基础回测、写描述

我负责：选数据集、定策略方向、看 PnL 曲线、决定提交

看起来"低效"，但实际产出更高、花费更少。

不是说 Agent 没用

Agent 在某些环节确实有用——比如自动化地跑 1/2/3 阶增强，这是纯机械性的工作，让 agent 做完全没问题。

但"决定做什么"和"判断做得好不好"这两个环节，目前还是人类更靠谱。

全自动是未来的方向，但不是现在的最优解。现在的最优解是：
把你的判断力放在 AI 的出口和入口，让 AI 在中间高速运转。
- [code_template] `ts_delta(close, 5)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
