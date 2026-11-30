---
title: "我的SA探索之路Combo Expression（一）"
type: forum_insight
permalink: memory/forum_insights/forum_34578843043351_-sa-combo-expression
item_id: 34578843043351
votes: 0
tags: [forum, general]
---

# 我的SA探索之路Combo Expression（一）

## Observations
- [summary] 我是8月15日拿到权限，试着自己组建SA，通过论坛学习，看看大佬们的经验，我最常用的三个combo表达式，供大家参考，也感谢论坛中的大佬们无私分享宝贵经验。

1.
等权combo：1

2.
单combo_a表达式：

combo_a(alpha,nlength=252,mode='algo1')（实测换成160效果也不错）

3.
多combo_a表达式：

w1=combo_a(alpha,nlength=40,mode='algo1');

w2=combo_a(alpha,nlength=160,mode='algo1');

w3=combo_a(alpha,nlength=252,mode='algo1');

signed_power(scale(w1)+scale(w2)+scale(w3),2)

这三种combo的我尝试效果区别比较大，背后的深层次含义我在还探索中，还有其他的combo的表达式的写法我尝试过，但是表现一般。

每个人的因子不一样，质量也不要，加权后的效果千秋万别，可能我试的效果，和你的效果不完全一样，建议大家可多去尝试，找到自己最合适的。
- [code_template] `signed_power(scale(w1)+scale(w2)+scale(w3),2)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
