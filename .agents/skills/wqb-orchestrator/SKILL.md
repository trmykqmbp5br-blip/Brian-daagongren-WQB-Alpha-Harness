---
name: wqb-orchestrator
description: Unique entry point for resuming a WQB alpha-mining campaign. Activate at session start or when the user asks to recover/continue. Verifies CURRENT.json SHA256 and emits the continuation point only.
---

# Orchestrator — 唯一开工入口

## 触发条件
- 会话开始 / 用户要求恢复上一役 / 交接续跑。

## 输入契约
- `campaigns/<id>/CURRENT.json`（≤20KB + SHA256）。
- `campaigns/<id>/alpha-index.tsv`（单行索引）。

## 核心命令
```bash
uv run wqb state check-constitution
uv run wqb digest --campaign campaigns/<id> --save-current  # 冻结 campaigns/<id>/CURRENT.json + SHA256
```
- SHA256 不匹配 → fail-closed，不按旧快照续跑。
- 只读索引行与快照，绝不把大 JSON / 逐日 PnL 读进上下文。

## 退出条件
给出：接续点、已证死方向、下一批 8 式计划（模板≥5 + 原创≥3 + 骨架多样性）。

## REJECT
- 跳过开工闸 / 快照校验失败仍续跑 / 读入原始 JSON 正文。
