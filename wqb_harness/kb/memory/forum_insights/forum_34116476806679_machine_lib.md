---
title: "Machine_lib的一些魔改建议"
type: forum_insight
permalink: memory/forum_insights/forum_34116476806679_machine_lib
item_id: 34116476806679
votes: 0
tags: [forum, high_turnover, low_margin]
---

# Machine_lib的一些魔改建议

## Observations
- [summary] 随着学习的深入，最初始的consultant代码开始不满足我们一些奇奇怪怪的需求，这里分享一下我觉得好用的一些修改

一、 在浏览lab时发现示例中指出EUR的一些数据可能在不同的国家差异较大，所以我们应该使用国家粒度的分组

所以我在二阶的代码中补充了一些EUR分组

`eur_group_14 = ["group_cartesian_product(country, market)","group_cartesian_product(country, sector)", "group_cartesian_product(country, industry)","group_cartesian_product(country, subindustry)"]`

二、 当屯屯鼠，把论坛中大佬分享的一些简单模板加入到一阶一起跑，后续也可以正常套二三阶。

三、 魔改get_alphas函数，用于跑完代码获取可提交的alpha

新增功能：

start/end time，精确到秒，而非天，可以记录跑代码的起止时间来筛选结果

根据response过滤checks有fail的alpha

筛除厂字形alpha，可通过传参控制是否执行

新增传参，可以拼接查询条件，如 '&margin>0.001&turnover<0.1'

`## 调用示例 th_tracker = my_get_alphas("08-03T08:00:00-04:00", "08-03T21:00:00-04:00", 1.58, 1, "EUR", 1000, "submit", True, "&is.turnover<0.15&is.margin>0.001")`

完整get_alphas函数代码：
https://codecopy.cn/post/3u3csq

大家有其他小技巧也可以分享出来~
- [code_template] `group_cartesian_product(country, market)","group_cartesian_product(country, sector)", "group_cartesian_product(country, industry)`
- [code_template] `group_cartesian_product(country, subindustry)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
