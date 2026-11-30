---
title: "[Alpha Agent Workflow 设计大赛] 口径先于 Agent：把研究纪律写进闸门与台账"
type: forum_insight
permalink: memory/forum_insights/forum_44733389477271_-alpha-agent-workflow
item_id: 44733389477271
votes: 0
tags: [forum, low_sharpe]
---

# [Alpha Agent Workflow 设计大赛] 口径先于 Agent：把研究纪律写进闸门与台账

## Observations
- [summary] 这套工作流里，Agent 不负责「多写公式」，只负责三件事：读字段、提假设、根据证据决定下一步。真正决定产出的，是一份统一口径文件、一组只返回 true/false 的闸门脚本，和一套允许被推翻的台账。工作流
不自动提交 Alpha

一、核心设计思路

我遇到的问题不是「Agent 不会写表达式」，而是长程研究里五件更贵的事：

规则记岔了——同一个门槛，今天 0.7、明天 0.5；

把「某字段族不行」当成「这个字段也不行」，没实测就判死；

把「达标条数」当成「独立信号数」，同族克隆互相撞车；

把额度摊薄到大量假设上，每个只跑一两次，跑满却没有信息量；

绩效「看着差不多」就去查 PC，把账号级限流额度烧在没必要的候选上。

这五件事，
没有一件能靠换更强的模型解决
，只能靠工程约束。所以我的设计只有三句话：

1. 回测是法官，不是教练

一条 alpha 的好坏，在按下 run 之前已经定了九成。真正翻盘的案例——跨轴混合、事件化持仓、换语义量——全部是
改信息集
，不是调参调出来的。所以大部分权重应该放在「让好东西出现在待回测列表里」：

每轮开工第一个动作不是想结构，而是
反查已提交池
：谁在赚、拥挤在哪根轴上；

选「强 × 低相关」，不选「最强」。门槛用
区内分位
而不是绝对值，否则不同 region 会一边饿死、一边放水；

一个反直觉但反复成立的事实：
Sh
- [code_template] `rank(rank(x))`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[LOW_SHARPE]]
