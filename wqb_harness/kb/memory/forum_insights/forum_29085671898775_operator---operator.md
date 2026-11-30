---
title: "Operator大师-用基础的operator实现复杂功能"
type: forum_insight
permalink: memory/forum_insights/forum_29085671898775_operator---operator
item_id: 29085671898775
votes: 0
tags: [forum, general]
---

# Operator大师-用基础的operator实现复杂功能

## Observations
- [summary] 集思广益，在目前自己已有的operator权限下，提出组合的尝试，延申目前已有operator的边界。评论请附上用例.
运算符和函数手册中文版 – WorldQuant BRAIN

例如

group_zscore

`group_zscore = (alpha - group_mean(alpha, market)) / group_std_dev(alpha, market)`

有的人没有std,可以

`group_zscore = (alpha - group_mean(alpha, market)) / power(power(alpha - group_mean(alpha, market), 2), 0.5)`
- [code_template] `group_mean(alpha, market)) / group_std_dev(alpha, market)`
- [code_template] `group_mean(alpha, market)) / power(power(alpha - group_mean(alpha, market), 2), 0.5)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
