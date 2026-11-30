---
title: "vector_neut 与 vector_proj 的关系"
type: forum_insight
permalink: memory/forum_insights/forum_35255552108951_vector_neut-vector_proj
item_id: 35255552108951
votes: 0
tags: [forum, self_correlation]
---

# vector_neut 与 vector_proj 的关系

## Observations
- [summary] 在wq平台上，有这样一对计算投影的操作符vector_neut(x,y) 与 vector_proj(x,y),其中vector_neut(x,y)是找到找到一个新的向量x' 使得x' 与 y垂直，从经济学角度而言既是消除了

因素y的影响，而vector_proj(x,y)却是计算向量x在y方向的投影向量 ，得出的向量y'与y是平行的关系，因此这两个操作存在如下相互替代的关系

vector_neut(x,y) = y - vector_proj(x,y)
类似的，regression_neut 与regression_proj 也有类似的关系，如果小伙伴缺少其中一个操作符，可以做这个公式来替换
- [code_template] `vector_neut(x,y) = y - vector_proj(x,y)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[SELF_CORRELATION]]
