---
name: wqb-skeptic-gate
description: Independent adversarial verdict at the submission exit. Activate when an alpha claims readiness. Uses a <=8KB task pack, no inheritance of the producer's context, max 2 rounds.
---

# Skeptic Gate — 独立对抗质询

## 触发条件
- 任一 alpha 宣称达标、准备进入人工确认台之前。

## 输入契约
- ≤8KB 任务包：checks + pnl_verdict + robust_audit + localSC/PC。
- 子代理不继承主会话，禁读产出者辩护词。

## 核心规则
- 至少 2 条对立方风险；PENDING 一律不视作 PASS。
- 结论 `PROCEED/TEST_FIRST/HOLD` 落盘只读哈希，主会话无权改写。

## 退出条件
裁决 JSON 落盘且缺项 explicit UNKNOWN。

## REJECT
- 含 PENDING 的假达标 / 过早宣布穷尽 / 证据重叠 >20%。
