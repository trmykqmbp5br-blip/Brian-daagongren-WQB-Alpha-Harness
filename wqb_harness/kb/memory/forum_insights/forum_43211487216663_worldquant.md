---
title: "WorldQuant 回测失败后，到底要不要重试？"
type: forum_insight
permalink: memory/forum_insights/forum_43211487216663_worldquant
item_id: 43211487216663
votes: 0
tags: [forum, general]
---

# WorldQuant 回测失败后，到底要不要重试？

## Observations
- [summary] 本文主要梳理回测流程和接口返回的状态，并区分平台错误与自身错误。限流、并发、网络等平台临时问题，可以等待或按规则重试；表达式、字段、参数和配置等自身错误，重新请求也不会改变结果，不应该再次回测，应该先修改内容。

主要涉及以下两个接口

用途

接口

代码根据什么判断

创建一条回测

`POST https://api.worldquantbrain.com/simulations`

HTTP 状态码 + 响应头
`Location`

查询这条回测的进度

`GET {Location}`
，例如
`GET /simulations/xxx`

响应头
`Retry-After`
+ JSON 的
`status`
、
`alpha`
、
`message/error`

`Location`
和
`Retry-After`
都是
HTTP 响应头
，不是 JSON 字段；
`status`
、
`alpha`
、
`message`
、
`error`
才是
接口返回 JSON 里的字段

第一步：提交回测时看什么？

提交接口是：

`POST /simulations`

普通回测提交的数据大致是：

`{ "type" : "REGULAR" , "settings" : { "..." : "..." }, "regular" : "rank(field_a)"`
- [code_template] `rank(field_a)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
