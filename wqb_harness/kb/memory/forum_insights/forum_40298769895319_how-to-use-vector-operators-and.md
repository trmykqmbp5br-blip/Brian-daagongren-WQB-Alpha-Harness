---
title: "How to use Vector Operators and Vector Data Fields."
type: forum_insight
permalink: memory/forum_insights/forum_40298769895319_how-to-use-vector-operators-and
item_id: 40298769895319
votes: 0
tags: [forum, general]
---

# How to use Vector Operators and Vector Data Fields.

## Observations
- [summary] Some Vector Operator Tips

Use the vec_avg() or vec_choose() operator in case of confusion regarding vector datafields value.
There is a lot of information in vector datafields but sometimes it might become confusing as to how to make use of the values contained in those vector data fields. Here in comes the vec_avg() operator, which is extremely useful since it calculates the average of the values present in the vector datafields for a particular day. It is also very useful as a way of representing the value of the datafield for that particular day. Sometimes, you might only require the latest or last value, after which all the remaining data is then changed into matrix format and ready for use to generate alphas.
There are also some vector data fields that can act as smart alternatives to the matrix fields.
Now let us consider that you want to use the risk-free interest rate in your alpha. There exists a matrix data field representing the same named as "fnd6_newqv1300_optrfrq," but its stock coverage for the USA is only 35%. On the other hand, there also exists another vector datafield representing the same as "fnd6_newqeventv110_optrfrq," but it is having 85% coverage. Therefore, it will be better to use this datafield rather than the former one. Although you cannot directly use this datafield in your alpha as you do it normally for matrix data type, you can instead use vec_avg(fnd6_newqeventv110_optrfrq).
Use the vec_sum() operator to add up the total daily values of some datafields.
The 'scl12_alltype_buzzvec' data field might be storing the daily sentiment volumes of the stocks and therefore vec_sum operator can sum up the total daily sentiment volume of the stock which will be very helpful in generating Delay-1 alphas.
For calculating the value of the data field at the nth position in case of vector data fields, vec_choose(datafield,nth=k) is the opera
- [code_template] `vec_avg() or vec_choose()`
- [code_template] `vec_avg(fnd6_newqeventv110_optrfrq)`
- [code_template] `vec_choose(datafield,nth=k)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
