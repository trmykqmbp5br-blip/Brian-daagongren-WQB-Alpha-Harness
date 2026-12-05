# kb/rules — 按需加载的实战细则分册

`AGENTS.md` 只保留主干流程、核心命令与硬红线（<= 3072 bytes）。本目录存放论坛细则，
由 AI 在对应阶段按需读取，不占顶层上下文。所有**数值阈值**仍以 `config/settings.yaml`
为唯一权威源；这里只解释“为什么”和“怎么做”。

| 分册 | 何时读 |
| :--- | :--- |
| `routing_and_genius.md` | 选赛道、配额分配、Pyramid 与 Genius 六维 |
| `expression_hygiene_and_tuning.md` | 写表达式、降换手、降 PC、**6 个算子主题族对照表** |
| `agent_discipline_and_aqp.md` | 探针、止损换轴、Station 3 审计、AQP 描述 |
| `region_glb.md` | 一切 GLB 相关工作 |

来源：`kb_drive_export/forum_insights_01..13` 与 `00_core_rules.md`。
