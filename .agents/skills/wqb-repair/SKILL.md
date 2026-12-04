---
name: wqb-repair
description: Symptom-driven single-variable repair for WQB alphas. Activate when a simulation fails a check and needs a prescription_id-based surgery. References dead-paths to avoid repeated failures.
---

# Repair — 症状诊断与单变量手术

## 触发条件
- 回测有失败检查项，需按药方做结构手术。

## 输入契约
- `diagnose` 输出（症状码）+ `prescription_id`；历史参考 `.agents/skills/wqb-repair/references/dead-paths.md`。

## 核心规则
- 一次只改一个轴（结构/字段/中性化），`validate-opt` 验证 `axes_changed=1`。
- 禁盲调 decay / 窗口 ±10% 雕花（见 dead-paths）。
- 降换手优先 `settings.decay`；降 PC 靠改持仓构成（`trade_when`/`ts_delta`/换中性化）。

## 核心命令
```bash
uv run wqb precheck --draft repaired.json --channel RA|ATOM|PPA
```

## 退出条件
`validate-opt` 通过且单轴改动；否则撤销。

## REJECT
- 纯数值微调 / 命中死路 / 多轴同时改动。
