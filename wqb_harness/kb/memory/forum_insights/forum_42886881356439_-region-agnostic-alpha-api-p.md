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
可用的中性化包
- [code_template] `ts_rank(close, 20)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
