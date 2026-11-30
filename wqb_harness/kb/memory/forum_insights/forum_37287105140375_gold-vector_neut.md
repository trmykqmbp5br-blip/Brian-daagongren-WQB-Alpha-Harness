---
title: "Gold也能减少一个操作符 操作符研究之vector_neut/group_vector_neut"
type: forum_insight
permalink: memory/forum_insights/forum_37287105140375_gold-vector_neut
item_id: 37287105140375
votes: 0
tags: [forum, self_correlation]
---

# Gold也能减少一个操作符 操作符研究之vector_neut/group_vector_neut

## Observations
- [summary] 这篇帖子的起因是看到了GM大佬 @
SJ65808
发的帖子【⭐Uncommon Operators⭐】 操作符研究之generalized_rank，教我们如何通过generalized_rank来等价{data} - group_mean({data},1,market)。巧妙的把两个操作符转化成了1个操作符。虽然我还没有这个操作符的权限，但是学到了很多。

可是，作为Gold，我们并没有这个操作符，那么我们如何来拯救我们的六维，从而不被GM大佬们甩开呢？

答案藏在我这个Gold也有权限的另一个操作符中
：vector_neut

首先要澄清的第一点就是，虽然这个操作符叫vector_neut，官方定义写的也是'For given vectors x and y, it finds a new vector x* (output) such that x* is orthogonal to y',但它并不是使用在vector类型数据中的。这是两个概念。

这个操作符所谓的vector，是指把同一时间内各个股票的x,y值的整体，看作两个向量，然后进行向量的减法。

这里让Gemini生成了个官方例子的简易说明版：vector_neut(open,close)

那么，vector_neut如何帮我们省下一个操作符，来等价{data} - group_mean({data},1,market)呢？

答案就是 vector_neut(x,1)

vector_neut(x,1)和 x - group_mean(x,1,market)是完全等价的

这里同样让Gemini为我们生成一下大致的计算过程

同样的，我们可以在Brain中计算来验证一下：

可以看到vector_neut(close,1)和close-group_mean(close,1,market)计算结果完全等价

看到这里，你也就又学会了一种省下一个操作符的方法！

2026.01.09更新

今天更新了Genius权限，拿到了
group_vector_neut
这个操作符的权限，刚好可以顺便更新一下帖子

可以看到，group_vector_neut(close,1,sector)和 close - group_mean(close,1,sector)也是完全等价的

这样就可以做到group在非mark
- [code_template] `group_mean({data},1,market)`
- [code_template] `vector_neut(open,close)`
- [code_template] `vector_neut(x,1)`
- [code_template] `vector_neut(x,1)和 x - group_mean(x,1,market)`
- [code_template] `group_mean(close,1,market)`
- [code_template] `group_vector_neut(close,1,sector)和 close - group_mean(close,1,sector)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[SELF_CORRELATION]]
