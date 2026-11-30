---
title: "【经验分享】我的上分之路：Gold→Master→Grandmaster"
type: forum_insight
permalink: memory/forum_insights/forum_38932709256727_-gold-master-grandma
item_id: 38932709256727
votes: 0
tags: [forum, high_turnover, low_sharpe, self_correlation, low_margin]
---

# 【经验分享】我的上分之路：Gold→Master→Grandmaster

## Observations
- [summary] 大家好，我是25年参加了IQC之后在7月1日左右拿到顾问权限的，刚开始什么都不懂，连ppa是什么都不知道，也不知道六维是什么，拿到权限的7天后才提交了自己的第一个顾问因子，最后也是从新手课和众多大佬的经验帖子里面逐渐熟悉规则，在789三个月里成功从gold冲到master，10 11 12三个月从master冲上了grandmaster。

(一)Gold→Master

在最终结算的时候我的六维:

我的提交与回测系统：

我在7月，只做了eur和usa两个地区，一共提交了55个alpha，采用的是传统一二三阶代码，完全没有修改，但是最多只会做到二阶；在8月，做了glb、eur、asi，一共提交了73个alpha,由于传统二阶代码会严重拉跨平均操作符和平均字段，于是我逐渐舍弃二阶，并修改一阶中的模板；在9月，只做了usa这一个地区，由于时间不充裕，只交了23个alpha，延续了8月的风格，以压操作符和字段为主。

我的combine:

当时也是很惊讶能有这么高，更新到6月也就是iqc期间，我的combine是0.34,第二次更新到7月，记得好像是1.2，第三次更新到8月，combine最高来到了2.38;提交的核心标准是margin要达标，turnover不能过高，其他的综合来看，觉得不是很难看就交了，除了二阶里面的group类型字段，几乎没有做过双字段的alpha。

(点塔图没有找到)

（二）Master
→
Grandmaster

最终结算的时候我的六维、combine、塔图:

相比于上个赛季，我的工作流变化挺大的，

1、提前过滤字段

在传统一阶回测的时候经常会遇到缺数据的字段，这样既浪费了回测数量，也严重影响了我的心情，于是我以一个塔为单位，例如把一个region内所有归属于model的全部字段直接回测，提前把那些缺数据的字段拉黑，提高了后续回测任务的效率，并利用数据库来记录，判断缺数据的字段也很简单，利用api获取回测出来的alpha的每年的sharpe有多少个0就行了。

2、优化模板流

在传统的一阶回测或者是论坛中的一些模板，其大多都有个共性，也就是探索度太大了，在有限的回测次数内，出货效率很低，并且类似的模板对同一个字段跑出来的alpha的相关性过高，有时会花费过多回测数量在一个难以出货的字段上面，于是我做出改进，把每个模板 的探索度降为1，具体做法为：固定时间参数，固定操作符，比如group_op(ts_op(x,day),g
- [code_template] `ts_op(x,day)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
