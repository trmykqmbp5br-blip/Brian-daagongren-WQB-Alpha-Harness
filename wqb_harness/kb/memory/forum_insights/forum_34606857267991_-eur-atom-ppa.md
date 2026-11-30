---
title: "关于EUR地区的atom,ppa类型的简单模板和经验分享"
type: forum_insight
permalink: memory/forum_insights/forum_34606857267991_-eur-atom-ppa
item_id: 34606857267991
votes: 0
tags: [forum, general]
---

# 关于EUR地区的atom,ppa类型的简单模板和经验分享

## Observations
- [summary] 我是IQC结束后7月份拿到的顾问权限。因为当时IQC交了很多表达式复杂，过拟合的alpha，导致我vf直接炸了，所以让我认识到了alpha的纯净和稳定的重要。所以我立马就开始了弄atom和ppa类型的alpha，也因为这种类型的alpha提交门槛低。

一、波动率调整

`x / ts_std_dev(x, d)`

当时也是ai推荐的一个简单模板，跑下来也还行，在eur的analyst也跑出了alpha

然后有的可以在外面套一层group_op( x , group)

这个模板ai给出的解释是

感觉下来就是这种alpha比较吃数据字段本身的强度，冷门的数据字段出货率还是有限。

或许可以尝试一下把ts_std_dev替换成其它数据字段，寻找一下有没有更多模板。

二、与常见的数据相除

`ts_bacfill(x/cap,500)`

更多的我就不展示了，感觉出货率还行。

这是我第一次来到wq就了解到的模板，当时是用fundamental与cap相除。因为基本面分析的这种数据与cap更大概率产生有经济学意义，积极的组合。推荐使用fundamental，model，analyst关于经济的这种。如果是news这种相除的话，主观上就感觉不符合，容易过拟合。

然后就这样一共交了34个alpha，这是这34alpha的表现，也不知道算好还是算坏

然后隔了一个多月现在的话也是重新开始交alpha了，现在的目标是多做atom，一个alpha里只有同数据集的数据字段，做到数据纯净，曲线稳定。

不知道大家做atom有没有什么好的方法和模板，比如有的数据集我会让里面的数据字段做加减乘除两两组合，或者有的数据字段会在外面套一层 signed_power（ x，2 ）， signed_power（ x，0.5），-inverse（x）这种。

不知道大家有没有想法或者看法，欢迎在评
- [code_template] `ts_std_dev(x, d)`
- [code_template] `ts_bacfill(x/cap,500)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
