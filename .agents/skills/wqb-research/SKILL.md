---
name: wqb-research
description: Dataset and field research for WQB alpha mining. Activate when selecting datasets, verifying field five-elements, or forming an economic hypothesis. Returns a <=30-line spec plus a falsification rule.
---

# Research — 数据集/字段研究

## 触发条件
- 选数据集 / 字段五要素核实 / 形成经济假说。

## 输入契约
- `wqb kb search` 摘要表（Top-7 核心 + 3 探索，只读摘要，4 列 TSV）。
- 目标 region/delay/universe。

## 核心命令（均为 cli.py 实存）
```bash
# 1) FTS5 摘要：Top-7 + 3 探索，stdout 仅 4 列 TSV，不含正文
uv run wqb kb search "<query>" --top 7 --explore 3
# 2) 定点切片读正文：统一使用 kb get（FTS5 摘要后的定点读取主路径）
uv run wqb kb get <item_id> --lines 1:80
```
- `kb get` 接受 `knowledge/<path>` 或 FTS5 `item_id`；`--lines A:B` 为 1-based，单次 ≤120 行（默认 `1:120`），超限报 `kb get FAILED`。
- `kb search` 可选 `--region <R>` 限定区域。
- **Layer 2 为空时 `kb search` 退出码 3**（不是 hits=0 的正常结果）。先查 `uv run wqb kb status`，
  再 `uv run wqb kb sync --source-dir <本地语料目录>` 灌库（支持 .md/.json/.sqlite）。
- Layer 1（`knowledge/canonical|templates`）始终可用，不依赖灌库。
- 字段五要素：数据集、覆盖率、类型（MATRIX/VECTOR）、90 天禁用表、语义。
- 本地 `datafields_cache` 查不到目标区字段时，先刷缓存再选字段：
  `uv run wqb state sync-fields --targets <区>/<延迟>/<宇宙>`（7 天内已同步自动跳过，0 消耗）。
- 自家先验优先：`knowledge/canonical/` 与 `wqb_harness/kb/rules/` 下的权威结论（精确路径见根 `AGENTS.md`）。

## 退出条件
≤30 行 Hypothesis Spec：机制、字段池、去拥挤/门控意图、目标家族 + 证伪规则。

## REJECT
- 凭空编造字段 / 未核实覆盖率 / 无证伪规则 / 复制社区拥挤做法。
