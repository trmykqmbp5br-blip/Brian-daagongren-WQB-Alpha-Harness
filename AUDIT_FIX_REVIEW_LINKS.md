# WQB Alpha Harness — `fix(ced11a4-audit)` Git 审核索引

> 提交：[6f26662](https://github.com/trmykqmbp5br-blip/Brian-daagongren-WQB-Alpha-Harness/commit/6f2666299829d953d170bfe32da993168ec5e7a5) — `fix(ced11a4-audit): repair 11 audit findings and wire dormant wheels`
> 分支：`master`（`ced11a4..6f26662` 已推送） · 改动：23 文件，+704 / -120 · 测试：542 passed
> 上一次提交：[ced11a4](https://github.com/trmykqmbp5br-blip/Brian-daagongren-WQB-Alpha-Harness/commit/ced11a4eac0291e2c177d4f7ff063faf50c60ff7)（五大缺口改造）。链接均固定到本提交 SHA。

## 一、5 处高危 Bug

| # | 文件 | 修复内容 |
| :--- | :--- | :--- |
| 1 | [state_gov.py](https://github.com/trmykqmbp5br-blip/Brian-daagongren-WQB-Alpha-Harness/blob/6f2666299829d953d170bfe32da993168ec5e7a5/wqb_harness/state_gov.py) | `update_campaign_counters` 改用 `indent=2, sort_keys=True` 算哈希，与 `verify_current` 一致 |
| 2 | [core/corr_policy.py](https://github.com/trmykqmbp5br-blip/Brian-daagongren-WQB-Alpha-Harness/blob/6f2666299829d953d170bfe32da993168ec5e7a5/wqb_harness/core/corr_policy.py) | 三角不等式剪枝 `all` → `any` |
| 3 | [quality_gate.py](https://github.com/trmykqmbp5br-blip/Brian-daagongren-WQB-Alpha-Harness/blob/6f2666299829d953d170bfe32da993168ec5e7a5/wqb_harness/quality_gate.py) | 去掉写死 2026，改查 PnL 末尾连续 60 个走平日 |
| 4 | [core/precheck_token.py](https://github.com/trmykqmbp5br-blip/Brian-daagongren-WQB-Alpha-Harness/blob/6f2666299829d953d170bfe32da993168ec5e7a5/wqb_harness/core/precheck_token.py) · [cli.py](https://github.com/trmykqmbp5br-blip/Brian-daagongren-WQB-Alpha-Harness/blob/6f2666299829d953d170bfe32da993168ec5e7a5/wqb_harness/cli.py) · [sim_runner.py](https://github.com/trmykqmbp5br-blip/Brian-daagongren-WQB-Alpha-Harness/blob/6f2666299829d953d170bfe32da993168ec5e7a5/wqb_harness/sim_runner.py) | 令牌绑定存活 nonce 文件防重放；`--live` 强制验签；透传 `--mode` |
| 5 | [ast_sandbox.py](https://github.com/trmykqmbp5br-blip/Brian-daagongren-WQB-Alpha-Harness/blob/6f2666299829d953d170bfe32da993168ec5e7a5/wqb_harness/ast_sandbox.py) | 复用 `sim_runner._settings_from_draft` 合并 draft settings，修正跨区 MD5/Lesson61 |

## 二、6 处中危与"轮子未装车"

| # | 文件 | 修复内容 |
| :--- | :--- | :--- |
| 1 | [daemon_scheduler.py](https://github.com/trmykqmbp5br-blip/Brian-daagongren-WQB-Alpha-Harness/blob/6f2666299829d953d170bfe32da993168ec5e7a5/wqb_harness/daemon_scheduler.py) | S_P 按 `(region,delay,category)` 分桶并除以 P_max=67 |
| 2 | [pipelines/alpha_submitter.py](https://github.com/trmykqmbp5br-blip/Brian-daagongren-WQB-Alpha-Harness/blob/6f2666299829d953d170bfe32da993168ec5e7a5/wqb_harness/pipelines/alpha_submitter.py) | 纯 PPA 上限按区分组、排除 REGULAR、叠加已提交 ledger |
| 3 | [state_gov.py](https://github.com/trmykqmbp5br-blip/Brian-daagongren-WQB-Alpha-Harness/blob/6f2666299829d953d170bfe32da993168ec5e7a5/wqb_harness/state_gov.py) | 冷却计数器复位同键、按实际腿数累加；canonical 追加前 4096B 锁 |
| 4 | [core/kb_store.py](https://github.com/trmykqmbp5br-blip/Brian-daagongren-WQB-Alpha-Harness/blob/6f2666299829d953d170bfe32da993168ec5e7a5/wqb_harness/core/kb_store.py) · [cli.py](https://github.com/trmykqmbp5br-blip/Brian-daagongren-WQB-Alpha-Harness/blob/6f2666299829d953d170bfe32da993168ec5e7a5/wqb_harness/cli.py) | `kb get` 支持按 FTS5 item_id 切正文 |
| 5a | [quality_gate.py](https://github.com/trmykqmbp5br-blip/Brian-daagongren-WQB-Alpha-Harness/blob/6f2666299829d953d170bfe32da993168ec5e7a5/wqb_harness/quality_gate.py) | `pc_preflight` 接入 cluster + 三角下限；`gate pc-preflight` 暴露 |
| 5b | [core/wqb_adapter.py](https://github.com/trmykqmbp5br-blip/Brian-daagongren-WQB-Alpha-Harness/blob/6f2666299829d953d170bfe32da993168ec5e7a5/wqb_harness/core/wqb_adapter.py) | `check_prod_correlation` 调用 `record_latency` |
| 6a | [robustness_audit.py](https://github.com/trmykqmbp5br-blip/Brian-daagongren-WQB-Alpha-Harness/blob/6f2666299829d953d170bfe32da993168ec5e7a5/wqb_harness/robustness_audit.py) | 邻域网格 + Decay 断崖纳入 verdict |
| 6b | [web/server.py](https://github.com/trmykqmbp5br-blip/Brian-daagongren-WQB-Alpha-Harness/blob/6f2666299829d953d170bfe32da993168ec5e7a5/wqb_harness/web/server.py) | Web 批准调用唯一 submitter 并回读 stage==OS 后才标蓝 |

## 三、知识包与配置

| 文件 | 说明 |
| :--- | :--- |
| [knowledge/canonical/ASI_and_GLB_regions.md](https://github.com/trmykqmbp5br-blip/Brian-daagongren-WQB-Alpha-Harness/blob/6f2666299829d953d170bfe32da993168ec5e7a5/knowledge/canonical/ASI_and_GLB_regions.md) | 新增：ASI/GLB 区域知识 |
| [knowledge/canonical/PPA_and_ATOM_tracks.md](https://github.com/trmykqmbp5br-blip/Brian-daagongren-WQB-Alpha-Harness/blob/6f2666299829d953d170bfe32da993168ec5e7a5/knowledge/canonical/PPA_and_ATOM_tracks.md) | 新增：PPA/ATOM 赛道知识 |
| [knowledge/canonical/SuperAlpha_playbook.md](https://github.com/trmykqmbp5br-blip/Brian-daagongren-WQB-Alpha-Harness/blob/6f2666299829d953d170bfe32da993168ec5e7a5/knowledge/canonical/SuperAlpha_playbook.md) | 新增：SuperAlpha 手册 |
| [knowledge/templates/verified_skeletons.md](https://github.com/trmykqmbp5br-blip/Brian-daagongren-WQB-Alpha-Harness/blob/6f2666299829d953d170bfe32da993168ec5e7a5/knowledge/templates/verified_skeletons.md) | 更新：已验证骨架 |
| [knowledge/templates/region_deadzones.md](https://github.com/trmykqmbp5br-blip/Brian-daagongren-WQB-Alpha-Harness/blob/6f2666299829d953d170bfe32da993168ec5e7a5/knowledge/templates/region_deadzones.md) | 更新：区域死区 |
| [.agents/skills/wqb-repair/references/dead-paths.md](https://github.com/trmykqmbp5br-blip/Brian-daagongren-WQB-Alpha-Harness/blob/6f2666299829d953d170bfe32da993168ec5e7a5/.agents/skills/wqb-repair/references/dead-paths.md) | 更新：死路字典 |
| [config/settings.yaml](https://github.com/trmykqmbp5br-blip/Brian-daagongren-WQB-Alpha-Harness/blob/6f2666299829d953d170bfe32da993168ec5e7a5/wqb_harness/config/settings.yaml) | 新增 P_max / monthly_ppa_cap / robustness 阈值 |
| [tests/test_ced11a4_audit_fixes.py](https://github.com/trmykqmbp5br-blip/Brian-daagongren-WQB-Alpha-Harness/blob/6f2666299829d953d170bfe32da993168ec5e7a5/wqb_harness/tests/test_ced11a4_audit_fixes.py) | 新增：11 项修复的回归测试 |
| [test_gap4_funnel.py](https://github.com/trmykqmbp5br-blip/Brian-daagongren-WQB-Alpha-Harness/blob/6f2666299829d953d170bfe32da993168ec5e7a5/wqb_harness/tests/test_gap4_funnel.py) | 更新三角剪枝断言为 any() 语义 |
| [GAP_REVIEW_LINKS.md](https://github.com/trmykqmbp5br-blip/Brian-daagongren-WQB-Alpha-Harness/blob/6f2666299829d953d170bfe32da993168ec5e7a5/GAP_REVIEW_LINKS.md) | 上一次（ced11a4）改造的审核索引 |

## 四、审核命令速查

```bash
uv run pytest -q
uv run wqb state check-kb
uv run wqb state check-constitution
```
