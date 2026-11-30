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
| language | `FASTEXPR` |

该因子的经济逻辑：用 SmartEstimate 未来 12 个月盈利收益率刻画 Value；先在行业内部回填缺失，再转换为个股自身过去 252 日的历史估值分位，最后在 `industry × country` 联合分组中消除国家与行业暴露。

---

## 2. wqb_cli 在体系中的职责

`wqb_cli` 是连接本地研究框架与 WorldQuant BRAIN API 的执行层，主要负责：

1. 认证与账户状态检查；
2. 数据集、字段、算子元数据读取；
3. Alpha 与 simulation 的只读查询；
4. 模板、结果、年度表现与相关性报告生成；
5. Durable SQLite simulation 的队列、checkpoint、导出与报告；
6. Alpha 提交前检查。

常用命令：

`wqb quick whoami`\
`wqb data datasets`\
`wqb data fields`\
`wqb data operators`\
`wqb quick alpha-report <alpha_id>`\
`wqb alpha get <alpha_id>`\
`wqb alpha check <alpha_id>`

认证信息、字段查询与报告统一保存在本地目录：

`{项目根目录}\arc_ra_data\{ALPHA_ID}\parent.json`\
`{项目根目录}\arc_ra_data\{ALPHA_ID}\children\`

这样一来，研究结论不依赖聊天上下文，后续人员可以从 JSON、SQLite、Markdown 和日志重建全过程。

---

## 3. 5-Agent Skill 的分工

本地 5-Agent 框架位于 `{项目根目录}\agent_framework`。

### 3.1 brain-alpha-orchestrator

负责：

- 定义研究目标；
- 决定使用 Regular smoke、ARC RA 或 repair run；
- 管理 simulation 授权与提交边界；
- 维护 run manifest 与事件账本；
- 确认不同 shard/checkpoint 互不
- [code_template] `group_cartesian_product(industry, country)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[CONCENTRATED_WEIGHT]]
