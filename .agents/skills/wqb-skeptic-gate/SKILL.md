---
name: wqb-skeptic-gate
description: Independent adversarial Zero-IS verdict at the submission exit. Activate when an alpha claims readiness. The review runs as a black box INSIDE a Python process (wqb skeptic) with no main-session context; the verdict is HMAC-signed. Max 2 rounds.
---

# Skeptic Gate — 独立对抗质询（黑盒）

## 触发条件
- 任一 alpha 宣称达标、准备进入人工确认台之前（`--mode readiness`）。
- Agent 宣称穷尽、要求换库/换赛道时（`--mode exhaustion`）：须交五维探索证据 + 正反举证词。

## 输入契约（物理分离，R3）
- **盲审载荷**：`uv run wqb skeptic --alpha-id <ID> --campaign <dir>`
  → 进程内 `pack_from_disk` 生成 `audits/skeptic_pack_<ID>.json`（**≤8KB**）。
  只含 `expression` / `settings` / `field_descriptions` / `complexity` /
  `ablation_hint` / `blind_summary`（布尔门禁）/ `check_states`（仅检查名）。
  **绝不含** checks 数值、yearly_stats、margin、Sharpe/Fitness/returns。
- **确定性证据**：`audits/skeptic_evidence_<ID>.json`（HMAC 签名，**不发给 LLM**），
  只有 `validate_verdict` 读它来判 PENDING / 完整性 / 相关性 / margin。

## 强制流程
1. `uv run wqb skeptic --alpha-id <ID> --campaign <dir> [--mode readiness|exhaustion]`：
   进程内 → `create_llm_client(settings.skeptic_llm)`（全新无历史 system_prompt，
   硬超时 `skeptic_llm.timeout_s`）→ `validate_verdict` → `save_verdict`（`write_signed_audit`）。
2. 校验：`pack_sha256` 一致；`signed_by == PYTHON_SKEPTIC_RUNNER` 且有 `_hmac`；
   ≥2 条风险每条点名公式内真实标识符（字段/算子/中性化轴/量纲）；
   `dimensional_consistency.ok == false` 或 `redundant_branches` 非空 → 强制 `TEST_ABLATION_FIRST`；
   pack 的 `ablation_hint` 判定可无损压缩 / 多中性化轴叠加而风险未提及 → 同样打回。
3. 退出码：`0` PASS；`1` REJECT；`3` `SKEPTIC_BACKEND_UNAVAILABLE`（无 Key / 超时）；`4` pack 失败。
   **exit 3 绝不放行**，确认台保持红灯。
4. 最多 2 轮；2 轮仍非 PROCEED → 维持 REJECT，不得无限重试。
5. **免 Key 子 Agent 通道**（无 LLM Key 时用当前 Harness 派生独立子 Agent 盲审）：
   1. `uv run wqb skeptic --alpha-id <ID> --campaign <dir> --pack-only` 生成 Zero-IS `skeptic_pack_<ID>.json`。
   2. 由当前 Harness（DeepSeek / Antigravity 等）派生独立无历史子 Agent，只读该 pack 输出 JSON（**必须原样回显 `pack_sha256`**）。
   3. `uv run wqb skeptic --alpha-id <ID> --campaign <dir> --verdict-file <json> --reviewer-mode subagent` 跑完 `validate_verdict()` 硬否决并盖 HMAC 签章。

## 边界
- `--verdict-file` 在生产环境须配 `--reviewer-mode subagent` 并经 `validate_verdict()` 验签（未验签/手改文件仍一律 `REJECT`）。
- 主会话**不得**代写裁决、不得跳过本步；`state pack-skeptic` 只用于人工排查。

## REJECT
- 手写/无签名裁决 / 含 PENDING 的假达标 / 风险无具体标识符 / 过早宣布穷尽 /
  证据重叠>20% / 忽略确定性消融提示 / 无证据文档。
