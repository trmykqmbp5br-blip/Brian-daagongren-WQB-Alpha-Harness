---
title: "借助 AI 编写 Super Alpha selection/combo 描述"
type: forum_insight
permalink: memory/forum_insights/forum_35030242269463_-ai-super-alpha-selection-c
item_id: 35030242269463
votes: 0
tags: [forum, general]
---

# 借助 AI 编写 Super Alpha selection/combo 描述

## Observations
- [summary] 提交 Super Alpha 时， Selection Expression and Combo Expression 的描述是必填。 当不知道如何写时候，可以借助 AI 工具来帮忙。 下面介绍一下我是如何借助Cursor 来写 Super Alpha 的 Selection/combo 描述的。
假如你写的 Selection Expression： if_else(in(datacategories, "analyst") || in(datacategories, "fundamental"), 1, 0)。  Combo Expression: 1。  打开 Cursor 编辑器。Ctrl+I 打开一个新的聊天。 Agent 选择 Auto.  聊天框写入如下内容：

`帮忙写一下 Super Alpha 的 Selection Expression/ Combo Expression 描述，使用用英文写。 Selection Expression: if_else(in(datacategories, "analyst") || in(datacategories, "fundamental"), 1, 0) Combo Expression: 1 可参考文档 @https://platform.worldquantbrain.com/learn/documentation`

Cursor 将会给出
Selection Expression 和 Combo Expression 的描述。如下图：

感觉写的还可以。 希望能帮助到不会写 Super Alpha 的selection/combo 描述的顾问朋友。
- [code_template] `if_else(in(datacategories, "analyst") || in(datacategories, "fundamental"), 1, 0)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
