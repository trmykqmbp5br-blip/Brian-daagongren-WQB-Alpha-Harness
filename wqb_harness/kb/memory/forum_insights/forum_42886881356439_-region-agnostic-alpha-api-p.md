---
title: "新功能Region Agnostic Alpha API回测的Payload格式及结果读取"
type: forum_insight
permalink: memory/forum_insights/forum_42886881356439_-region-agnostic-alpha-api-p
item_id: 42886881356439
votes: 0
tags: [forum, high_turnover, concentrated_weight]
---

# 新功能Region Agnostic Alpha API回测的Payload格式及结果读取

## Observations
- [summary] 新功能Region Agnostic Alpha API回测的Payload格式如下所示：

`{ "type": "REGION_AGNOSTIC" , "settings": { "instrumentType": "EQUITY", "region": "ALL", "universe": "LARGE", "delay": 1, "decay": 50, "neutralization": "SLOW_AND_FAST", "truncation": 0.05, "pasteurization": "ON", "testPeriod": "P0Y", "maxTrade": "OFF", "maxPosition": "OFF", "language": "FASTEXPR", "visualization": false, "unitHandling": "VERIFY", "nanHandling": "ON" }, "regular": "ts_rank(close, 20)" }`

和以前的区别就是加粗的部分：传统FASTEXPR的payload的type是"REGULAR"，而
新功能的type改成“REGION_AGNOSTIC”即可。其余部分没有区别。

Region为ALL。
Universe有LARGE/MEDIUM/SMALL三个可选。
可用的中性化包括：NONE, REVERSION_AND_MOMENTUM, STATISTICAL, CROWDING, FAST, SLOW, MARKET, SECTOR, INDUSTRY, SUBINDUSTRY, SLOW_AND_FAST。

此外需要注意的是，新功能读取回测结果的格式也不太相同。新功能回测完成后默认返回的是Parent alpha的id。但通过api.worldquantbrain.com/alphas/{Parent_id}并不能直接读取到children alpha的is数据，只能读取到各个Children alpha的id。
需要再额外针对各个Children alpha id调用api.worldquantbrain.com/alphas/{Children_id}才能读取到各个地区的is结果。

api.worldquantbrain.com/alphas/{Parent_id} 返回的数据结果如下：

`{
"id": "aaaaaaaa",
"type": "RA_PARENT",
"author": "RM49262",
"settings": {
"instrumentType": "EQUITY",
"region": "ALL",
"universe": "LARGE",
"delay": 1,
"decay": 0,
"neutralization": "MARKET",
"truncation": 0.08,
"pasteurization": "ON",
"unitHandling": "VERIFY",
"nanHandling": "OFF",
"maxTrade": "OFF",
"maxPosition": "OFF",
"language": "FASTEXPR",
"visualization": false,
"startDate": "2014-01-01",
"endDate": "2023-12-31"
},
"regular": {
"code": "returns",
"descripti`
- [code_template] `ts_rank(close, 20)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
