---
title: "【Community Leader - 因子构造】基于网页版AI生成基础因子的实战案例"
type: forum_insight
permalink: memory/forum_insights/forum_36803269037335_-community-leader---ai
item_id: 36803269037335
votes: 0
tags: [forum, general]
---

# 【Community Leader - 因子构造】基于网页版AI生成基础因子的实战案例

## Observations
- [summary] 最近看了一些关于AI和mcp的帖子和讨论，不得不感叹AI实在是太强大了，在当前背景下一定要把AI利用好。目前论坛中关于AI的使用集中在MCP优化alpha、MCP解决部分地区的robust和一些warning问题上，本文提供一种额外的视角，从更加贴近大家生活的网页版AI出发（网页版AI可能更加满血），利用大模型来输出得到一些基础因子，以便后续进一步回测和优化。

以下案例中使用的是Gemini网页版，推荐使用一些有长上下文的AI进行测试。

1.基于特定数据集构造基础因子，以下为我输入的提示词：

由于alpha表达式就是operator+datafield的组合，所以我在输入时给了AI两个文件，第一个文件中是我能使用的所有operator的介绍，例如：

你需要告诉AI这些operator是干什么用的，他才能更好的帮你组合出基础因子。

第二个文件是数据集文件，这个文件中的内容就比较简单，第一列是datafield的名称，第二列是其对应的description，告诉AI这些数据字段的含义。

有了这两个要素，AI就能为你输出一些“有经济学意义”的基础因子了：

获取了这些基础因子之后，我现在想到有三种方法对这些因子做进一步操作：

1.将这些基础因子进行回测，挑选出有信号的因子与网页AI进行进一步讨论，比如“

ts_rank(ts_backfill(xxxx, 120), 252)

经过回测，以上基础因子有明显的信号，但当前指标还有优化空间，请帮我思考一些改进的方向”

2.通过论坛中分享的因子优化工作流进行优化

3.将这些基础因子看作是一个datafield，带入模板进行回测

以下是我基于上述 基础因子+优化方法 后提交的几个alpha的表现，供大家参考：

pc0.39

pc0.62

实战案例2: 基于特定的operator进行基础因子构建

因为我目前还没有使用过ts_kurtosis这个操作符，所以我想让AI基于这个操作符给我输出一些基础因子，提示词如下：

同样的，AI会给你输出一些基于这个operator且有经济学意义的基础因子，供你后续进一步研究
- [code_template] `ts_rank(ts_backfill(xxxx, 120), 252)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
