---
title: "使用 wqb_cli 与 5-Agent Skill 生产 ARC Alpha：方法、过程与复盘"
type: forum_insight
permalink: memory/forum_insights/forum_43751072243735_-wqb_cli-5-agent-skill-ar
item_id: 43751072243735
votes: 0
tags: [forum, concentrated_weight, self_correlation]
---

# 使用 wqb_cli 与 5-Agent Skill 生产 ARC Alpha：方法、过程与复盘

## Observations
- [summary] ## 1. 摘要

第一个可以提交的ARC因子是由 `wqb_cli` 的可审计数据接口、持久化 simulation 工具与本地 5-Agent Skill 框架共同产出。

最终表达式：

`group_neutralize(`\
`  rank(`\
`    ts_rank(`\
`      group_backfill(`\
`        ep_m_6,`\
`        industry,`\
`        60`\
`      ),`\
`      252`\
`    )`\
`  ),`\
`  densify(`\
`    group_cartesian_product(industry, country)`\
`  )`\
`)`

提交版本的 settings：

| 参数 | 值 |
| --- | --- |
| instrumentType | `EQUITY` |
| type | `REGION_AGNOSTIC` |
| region | `ALL` |
| universe | `LARGE` |
| delay | `1` |
| decay | `5` |
| neutralization | `NONE` |
| truncation | `0.0` |
| nanHandling | `OFF` |
| langua
- [code_template] `group_cartesian_product(industry, country)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[CONCENTRATED_WEIGHT]]
