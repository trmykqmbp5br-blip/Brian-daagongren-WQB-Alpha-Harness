---
title: "关于降Prod Correlation的实践（一）"
type: forum_insight
permalink: memory/forum_insights/forum_39118594803095_-prod-correlation
item_id: 39118594803095
votes: 0
tags: [forum, general]
---

# 关于降Prod Correlation的实践（一）

## Observations
- [summary] 原始表达式：group_zscore(vec_avg(mdl109_cfroe), subindustry)

回测结果
Power Pool Correlation
结果
Prod Correlation
结果
分析：Prod Correlation离达标很远使用一般decay等调整难于达成效果， 考虑在尽量不影响信号的多空方向性的情况下是不是可以稍微改变分散程度，修改后表达式 arc_sin(group_zscore(vec_avg(mdl109_cfroe),subindustry))
回测结果
Power Pool Correlation
结果
Prod Correlation
结果
Correlation变化
思考
：
1. arc_sin的参数在[-1,1]，超出部分就为NAN，可能因此造成结果中的long_count和short_count有了些许变化
2. [-1,1]中的部分在arc_sin操作之后分散了
之后我在lab中看了mdl109_cfroe的value分布，基本在[-3，3]区间正态分布，mean基本也都是0，因此在group_zscore后可能超出[-1,1]的部分应该并不多，可能因此long_count和short_count变化比较小
- [code_template] `group_zscore(vec_avg(mdl109_cfroe), subindustry)`
- [code_template] `group_zscore(vec_avg(mdl109_cfroe),subindustry))`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
