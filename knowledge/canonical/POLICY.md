# canonical/ — 定版结论收录纪律

> 本目录只收录**经证据复核、可长期复用**的结论（区域硬约束、平台机制、通道规则）。
> 历史战役跑出的经验结论已按新纪律全部清除——当时的约束条件比现在严格得多，
> 那些结论会误导新的探索，保留它们等于用过期地图导航。

## 收录门槛

1. **必须有可复现证据**：社区实测帖编号，或本仓 `audits/` 里带 HMAC 的裁决 + `batch_id`。
2. **只记结论，不记流水账**：不写"第几批试了什么"，只写"什么条件下什么做法成立/不成立"。
3. **必须声明作用域**：区域 / 宇宙 / delay / 通道；脱离作用域的结论一律不收录。
4. **单文件 ≤ 4KB**（`wqb state check-kb` 硬拦截），超了就拆文件。

## 与其他层的关系

| 层 | 位置 | 内容 |
| :--- | :--- | :--- |
| 平台机制 | `wqb_harness/kb/rules/` | 平台规则、计数口径、Lesson 61（以 settings.yaml 为准） |
| 机制死路 | `.agents/skills/wqb-repair/references/dead-paths.md` | 官方/社区已证实的机制层面死路 |
| 定版结论 | `knowledge/canonical/`（本目录） | 经复核的区域/赛道结论 |
| 有效骨架 | `knowledge/templates/verified_skeletons.md` | 带来源与实测的表达式结构 |
| 战役台账 | `campaigns/<id>/` | 本役事实，不跨役复用 |

## 清理记录

- 2026-12-05：删除旧 DEU/ASI/GLB/PPA/SA 四份定版文档、区域死区表、dataset_priors 先验、
  三份症状字典（fitness/margin/pc），以及全部战役 BLOCKERS/CLOSEOUT/hypothesis 笔记。
  原因：均为早期严格约束下的单次战役结论，与当前判定口径不一致。
