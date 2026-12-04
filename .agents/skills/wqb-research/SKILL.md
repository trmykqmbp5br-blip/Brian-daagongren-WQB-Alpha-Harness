---
name: wqb-research
description: Dataset and field research for WQB alpha mining. Activate when selecting datasets, verifying field five-elements, or forming an economic hypothesis. Returns a <=30-line spec plus a falsification rule.
---

# Research — 数据集/字段研究

## 触发条件
- 选数据集 / 字段五要素核实 / 形成经济假说。

## 输入契约
- `wqb kb search` 摘要表（Top-7 核心 + 3 探索，只读摘要）。
- 目标 region/delay/universe。

## 核心命令
```bash
uv run wqb kb search "<query>" --top 7 --explore 3
uv run wqb kb read <item_id>
```
- 字段五要素：数据集、覆盖率、类型（MATRIX/VECTOR）、90 天禁用表、语义。
- 自家先验优先：`knowledge/canonical/` 与 `wqb_harness/kb/rules/` 下的权威结论（精确路径见根 `AGENTS.md`）。

## 退出条件
≤30 行 Hypothesis Spec：机制、字段池、去拥挤/门控意图、目标家族 + 证伪规则。

## REJECT
- 凭空编造字段 / 未核实覆盖率 / 无证伪规则 / 复制社区拥挤做法。
