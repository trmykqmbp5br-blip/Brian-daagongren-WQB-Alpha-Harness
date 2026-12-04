---
name: wqb-skeptic-gate
description: Independent adversarial verdict at the submission exit. Activate when an alpha claims readiness. Mandatory real Subagent dispatch with no main-session context; verdict file hash-checked. Max 2 rounds.
---

# Skeptic Gate — 独立对抗质询

## 触发条件
- 任一 alpha 宣称达标、准备进入人工确认台之前。

## 输入契约
- ≤8KB 任务包：`wqb state pack-skeptic --alpha-id <ID> --input bundle.json --campaign <dir>`
  → `audits/skeptic_pack_<ID>.json`（含 `pack_sha256`，只读）。
- 子代理**必须**由宿主 Subagent 工具（`sandbox` 或 `agent`）真实派发；
  **禁止**主会话“切换审计官视角”自问自答（那不是独立质询）。

## 强制流程
1. 用 `subagent` 派发独立审计员：任务包仅为 pack 文件路径 + hash；
   **不继承主会话上下文，禁读产出者辩护词**。
2. 子代理输出 `PROCEED/TEST_FIRST/HOLD` + **≥2 条对立方风险** + `pack_sha256`。
3. 主会话调用 `validate_verdict(verdict, pack=pack)` 校验：hash 不符 / PENDING /
   缺证据 / 风险<2 / 非 PROCEED → 一律 REJECT。
4. 裁决落盘 `audits/skeptic_verdict_<ID>.json`（附只读哈希，主会话无权改写）。
5. 最多 2 轮；2 轮仍非 PROCEED → 维持 REJECT，不得无限重试。

## REJECT
- 主会话自言自语冒充独立子代理 / 含 PENDING 的假达标 / 过早宣布穷尽 / 证据重叠>20% / 无裁决文件。
