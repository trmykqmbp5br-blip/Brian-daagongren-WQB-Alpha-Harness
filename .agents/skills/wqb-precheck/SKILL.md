---
name: wqb-precheck
description: Deterministic pre-simulation guard. Activate before any expression reaches the simulator. Runs AST self-heal, ghost-op rejection, vector wrapping, Lesson 61 routing and MD5 dedup in under 1 second.
---

# Precheck — 仿真前确定性闸门

## 触发条件
- 任何表达式落盘后、调用 `wqb sim` 之前。

## 输入契约
- `campaigns/<id>/batch_draft.json`（`expressions` 或 `batch`）+ `--channel RA|ATOM|PPA`。
- 单字段 Pure ATOM 双标可加 `--allow-ppa-dual`（或 `delay==0` 自动豁免），免于为躲强制分流硬堆 9+ 算子。

## 核心命令
```bash
uv run wqb precheck --draft batch.json --channel RA
```
- 复用 `ast_sandbox`：expression_gate + op_compressor + optimization_guard + MD5。
- 预检默认只读指纹库（persist=False），不会把未模拟草稿当重复拦截。
- exit 0 放行 / 1 有 REJECT / 2 非法调用。

## 退出条件
exit 0 且 stdout 单行 `ok=True`；否则按错误修结构，不做参数微调。

## REJECT
- 幽灵算子 / 栈武器 / 常数权重 / 非 PPA 被强制路由 / 重复或伪变异指纹。
