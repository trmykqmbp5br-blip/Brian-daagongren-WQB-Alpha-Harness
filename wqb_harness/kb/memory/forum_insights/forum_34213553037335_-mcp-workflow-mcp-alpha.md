---
title: "【MCP WorkFlow】一个使用MCP来给Alpha写描述并获取更多启发的工作流"
type: forum_insight
permalink: memory/forum_insights/forum_34213553037335_-mcp-workflow-mcp-alpha
item_id: 34213553037335
votes: 0
tags: [forum, general]
---

# 【MCP WorkFlow】一个使用MCP来给Alpha写描述并获取更多启发的工作流

## Observations
- [summary] 我们都知道，要发挥MCP的功能，就需要把它当作我们的秘书。以下是一个参考工作流，你可以让它照着做，并把Alpha表达式和Region给它，就能给你Alpha进行解释，并给你进一步点塔的启发，和撰写description的台词。

Alpha Explanation Workflow

This manual provides a step-by-step workflow for analyzing and explaining a WorldQuant BRAIN alpha expression. By following this guide, you can efficiently gather the necessary information to understand the logic and potential strategy behind any alpha.

Step 1: Deconstruct the Alpha Expression

The first step is to break down the alpha expression into its fundamental components:
data fields
and
operators

For example, given the expression
`quantile(ts_regression(oth423_find,group_mean(oth423_find,vec_max(shrt3_bar),country),90))`
:

Data Fields:

`oth423_find`
,
`shrt3_bar`

Operators:

`quantile`
,
`ts_regression`
,
`group_mean`
,
`vec_max`

Step 2: Analyze Data Fields

Use the
`brain-platform-mcp`
tool
`get_datafields`
to get detailed information about each data field.

Tool Usage:

`xml <use_mcp_tool> <server_name>brain-platform-mcp</server_name> <tool_name>get_datafields</tool_name> <arguments> { "instrument_type": "EQUITY", "region": "ASI", "delay": 1, "universe": "MINVOL1M", "data_type": "VECTOR", "search": "shrt3_bar" } </arguments> </use_mcp_tool>`

Tips for effective searching:

Specify Parameters:
Always provide as much information as you know, including
`instrument_type`
,
`region`
,
`delay`
,
`universe`
, and
`data_type`
(
`MATRIX`
or
`VECTOR`
).
- [code_template] `quantile(ts_regression(oth423_find,group_mean(oth423_find,vec_max(shrt3_bar),country),90))`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
