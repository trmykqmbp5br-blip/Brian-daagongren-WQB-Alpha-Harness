---
title: "[BRAIN TIPS] How to use vector operators and vector data fields"
type: forum_insight
permalink: memory/forum_insights/forum_14902471049239_-brain-tips-how-to-use-vector-o
item_id: 14902471049239
votes: 0
tags: [forum, general]
---

# [BRAIN TIPS] How to use vector operators and vector data fields

## Observations
- [summary] Some useful vector operator tips:

Use vec_avg() or vec_choose() operator to leverage vector fields value when confused.
Vector datafields hold a lot of valuable information, but sometimes, it might be difficult to understand how to use the values stored in the vector datafields for any given day. In such cases, the vec_avg() operator is very useful as it takes the average values in the vector for the day which can be used as a good representation of the value of the datafield for that day. Alternatively, sometimes you only need the latest or last value after which all the data is converted to matrix format and ready to use to create alphas.

Some vector data fields can be used as smart alternatives to matrix fields
Let’s say you want to use the risk free interest rate in your alpha. You can find that the matrix field that represents the same - “fnd6_newqv1300_optrfrq” has a stock coverage of only 35% in USA, however there is also a vector datafield that represents the same “fnd6_newqeventv110_optrfrq” and has a coverage of 85%, thus it is much better to use the vector datafield. That said, you cannot directly use this field in your alphas as you normally do for matrix data type. Instead of using “fnd6_newqeventv110_optrfrq” directly for the risk free rate, you can instead use vec_avg(fnd6_newqeventv110_optrfrq).

Use vec_sum() operator to calculate the total daily values of some datafields.
Eg. ‘scl12_alltype_buzzvec’ datafield can have sentiment volume of stocks stored through the day. Thus vec_sum operator can give total daily sentiment volume of the stock, which is useful for creating Delay-1 alphas.

For choosing
the last value stored in the vector datafield for the day
, vec_choose(datafield,nth=k) is a useful operator. This can be very useful for creating
Delay-0 alphas
as using this operator can take the latest value of the data
- [code_template] `vec_avg() or vec_choose()`
- [code_template] `vec_avg(fnd6_newqeventv110_optrfrq)`
- [code_template] `vec_choose(datafield,nth=k)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
