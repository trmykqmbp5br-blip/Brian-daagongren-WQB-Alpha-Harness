---
name: wqb-skeptic-gate
description: Independent adversarial verdict at the submission exit. Activate when an alpha claims readiness. Mandatory real Subagent dispatch with no main-session context; verdict file hash-checked. Max 2 rounds.
---

# Skeptic Gate — 独立对抗质询

## 触发条件
- 任一 alpha 宣称达标、准备进入人工确认台之前（`--mode readiness`）。
- Agent 宣称穷尽、要求换库/换赛道时（`--mode exhaustion`）：须交五维探索证据 + 正反举证词。

## 输入契约
- ≤8KB 任务包：`wqb state pack-skeptic --alpha-id <ID> --campaign <dir>`
  → `audits/skeptic_pack_<ID>.json`（含 `pack_sha256`，只读）；readiness 证据直接取自磁盘上已签名的 audits，不再依赖手工填写的 bundle.json。
- 子代理**必须**由宿主真实 Subagent 派发（本宿主为 Antigravity 的 `subagent` 工具，
  派发时**只传** `audits/skeptic_pack_<ID>.json` 路径 + `pack_sha256`，不继承主会话上下文）。
  **禁止**主会话“切换审计官视角”自问自答；宿主无子代理能力时 `skeptic` 维度保持红灯，**严禁跳过**。

## 强制流程
1. 用 `subagent` 派发独立审计员：任务包仅为 pack 文件路径 + hash；
   **不继承主会话上下文，禁读产出者辩护词**。
2. 子代理输出 `PROCEED/TEST_FIRST/HOLD` + **≥2 条对立方风险** + `pack_sha256`。
3. 主会话执行 `uv run wqb state verify-skeptic --alpha-id <ID> --verdict-file <raw.json> --campaign <dir> [--mode readiness|exhaustion]`：
   内部 `validate_verdict(verdict, pack=pack, mode=...)` 校验 hash / PENDING / 缺证据 / 风险<2 / 非 PROCEED；
   `exhaustion` 模式另验五维探索证据非空 + 正反举证词重叠 <20%。
4. 仅 PASS 时由 `save_verdict` 落盘 `audits/skeptic_verdict_<ID>.json`（附 `pack_sha256` + `signed_by=VALIDATE_VERDICT`，主会话无权手写）。
5. 最多 2 轮；2 轮仍非 PROCEED → 维持 REJECT，不得无限重试。

## REJECT
- 主会话自言自语冒充独立子代理 / 含 PENDING 的假达标 / 过早宣布穷尽 / 证据重叠>20% / 无裁决文件。
