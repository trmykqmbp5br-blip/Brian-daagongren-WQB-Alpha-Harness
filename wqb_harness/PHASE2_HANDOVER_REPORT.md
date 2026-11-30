# WQB Alpha Harness Workflow — Phase 2 交接验收报告

> **交付时间**：2026-11-30  
> **交付角色**：执行引擎（Antigravity） → 架构师（Gemini）  
> **工作区路径**：`d:\Brian 打工人\wqb_harness`  
> **对应规格书**：`WQB_Alpha_Workflow_Phase2_Spec`（最新修订版）

---

## 1. Task 0 – Task 5 实现清单与 SQLite 幂等迁移确认

### 1.1 SQLite 幂等迁移与生产库完整性确认
对已有生产数据库 `wqb_harness/data/wqb_state.db` 执行幂等迁移（`PRAGMA table_info(alphas_record)` 检查后按需 `ALTER TABLE`，零删库/零重建）：
- 新增列已就绪：`tier INTEGER NOT NULL DEFAULT 0`、`review_json TEXT`、`rank_sign_ratio REAL` 及索引 `idx_alphas_region_dataset_tier`。
- 实测验证结果：`prod_db_cols_ok: True | usa_os_pnl: 40 | distinct_fields: 29` —— **原有 40 条 USA 活跃 OS Alpha PnL 及 29 个已提交字段记录完好无损**。
- `--dry-run` 模式默认使用隔离库 `wqb_harness/data/wqb_dry_run_state.db`，确保离线演练零污染生产数据库。

### 1.2 增量模块与配置清单
| 任务 | 新增 / 升级文件 | 核心交付能力 |
| :--- | :--- | :--- |
| **Task 0**（底座微升级 & 配置） | `config/settings.yaml`、`config/enhancement_templates.yaml`、`core/config.py`、`core/storage.py`、`core/wqb_adapter.py`、`core/local_corr.py`、`core/gates.py` | 补齐 `ast_and_vector` / `llm` / `phase2` 配置与 1/2/3 阶模板；`sync_os_alphas(..., stale_days=7)` 过期增量刷新；`build_rank_sign_pair_batch` 与 `build_rank_sign_single_batch`；`compute_local_self_corr_stats`（支持 `MIRROR_WARNING`）；SQLite 幂等迁移及 `fetch_pending_seeds` / `mark_seed_explored` / `fetch_alphas_by_tier` / `update_alpha_audit_result`。 |
| **Task 1**（LLM 抽象与极简 Prompt） | `core/llm_client.py`、`core/prompts.py`、`tests/test_llm_client.py` | `BaseLLMClient` + `OpenAICompatibleLLMClient` + `GeminiLLMClient` + `AntigravityCLILLMClient`（强制 `--print --print-timeout=0s --disable-slash-commands`）+ `MockLLMClient`；`bare_signal_instant` 硬关闭 thinking/reasoning，`review_reasoning` 开启思考；JSON/Pydantic 失败带错误反馈重试；Prompt A（仅 `id`+`description`）与 Prompt B（至少 2 条具体反面质疑与风险）。 |
| **Task 2**（离线裸信号生成与清洗） | `pipelines/seed_generator.py`、`tests/test_seed_generator.py` | 过滤 `banned_90d` / 空描述 / `coverage < 0.50`，按前缀自然排序并限制每批 `heavy <= 20%`，严格剥离次要元数据喂给 Instant LLM；经 `ast_corrector` 修复校验、VECTOR 字段自动展开（上限 3 个 `vec_ops`）、90 天与全 heavy 字段拦截后去重写入 `seed_signals`。 |
| **Task 3**（预算控制与 1/2/3 阶增强） | `pipelines/enhancer.py`、`tests/test_enhancer.py` | `SimBudgetTracker` 强约束正 4 的倍数；按 `shared_settings` 严格 exact-4 打包（不足 4 条入 `deferred_queue` 绝不降级单跑）；MD5 跳过支持断点续跑；Tier 0 零 Sharpe 比例熔断；层间死因子过滤 + 三通道 `abs(corr)` 衰减剪枝；自动拦截同轴双中和；达标数 `>= target_promising_count` 触发早停跳过后续阶数。 |
| **Task 4**（终审门禁与双面辩论） | `pipelines/final_auditor.py`、`tests/test_final_auditor.py` | Stage 4.1 零成本本地预检（有符号 `max(corr)` + `uses_seen_field` 切换 0.60/0.40 + `min_corr <= -0.75` 附 `MIRROR_WARNING`）；Stage 4.2 成对/单候选 exact-4 Rank/Sign（`tier=9`，绝不重跑原式）；Stage 4.3 300s 物理锁 ProdCorr；Stage 4.4 Reasoning AI 双面辩论（`REJECT` 绝不标蓝，非 `dry_run` 且合规时仅调用 `mark_alpha_blue`，**严禁暴露或调用 `submit_alpha`**）；Stage 4.5 自动导出 Markdown + CSV 终审报表。 |
| **Task 5**（CLI 总控与断点续跑） | `pipelines/run_phase2.py`、`tests/test_run_phase2.py` | 标准库 `argparse` 实现 `generate-seeds`、`enhance`、`final-audit`、`run-all` 四子命令；启动前校验 `--max-sims` 为 4 的倍数；非 `--dry-run` 自动 `authenticate()` + 7 天增量 `sync_os_alphas()`；控制台 + 文件双通道日志输出。 |

---

## 2. `pytest -v wqb_harness/tests/` 完整回归结果

原有 28 项 Phase 1 单元测试 + 1 项 Task 0 迁移单测 + 14 项 Phase 2 新增单测，共 **43/43 100% PASS**：

```text
============================= test session starts =============================
platform win32 -- Python 3.12.14, pytest-9.2.0, pluggy-1.7.0 -- D:\Brian 打工人\.venv\Scripts\python.exe
cachedir: .pytest_cache
rootdir: D:\Brian 打工人
configfile: pyproject.toml
collecting ... collected 43 items

wqb_harness/tests/test_ast_corrector.py::test_alias_and_ts_window_keyword_repair PASSED [  2%]
wqb_harness/tests/test_ast_corrector.py::test_mandatory_keyword_operators_repair PASSED [  4%]
wqb_harness/tests/test_ast_corrector.py::test_group_quote_stripping_and_same_axis_neutralization PASSED [  6%]
wqb_harness/tests/test_ast_corrector.py::test_vector_field_expansion_skips_already_wrapped PASSED [  9%]
wqb_harness/tests/test_ast_corrector.py::test_whitelist_validation_catches_hallucinations PASSED [ 11%]
wqb_harness/tests/test_ast_corrector.py::test_fastexpr_ternary_logic_and_multistatement_local_vars PASSED [ 13%]
wqb_harness/tests/test_enhancer.py::test_budget_tracker_stops_gracefully_at_max_sims_8 PASSED [ 16%]
wqb_harness/tests/test_enhancer.py::test_tier2_filters_same_axis_double_neutralization_without_spending_quota PASSED [ 18%]
wqb_harness/tests/test_enhancer.py::test_early_stopping_skips_tier3_when_promising_target_reached PASSED [ 20%]
wqb_harness/tests/test_enhancer.py::test_resume_after_budget_interruption_skips_already_simulated_md5 PASSED [ 23%]
wqb_harness/tests/test_final_auditor.py::test_paired_and_single_rank_sign_batches_verdict_reject_and_reports PASSED [ 25%]
wqb_harness/tests/test_final_auditor.py::test_seen_field_blocks_self_corr_045_while_fresh_field_allows_045 PASSED [ 27%]
wqb_harness/tests/test_gates.py::test_ra_strict_warning_vs_diagnostic_warning PASSED [ 30%]
wqb_harness/tests/test_gates.py::test_dead_alpha_detection_for_20_trailing_zero_pnl_days_and_low_coverage PASSED [ 32%]
wqb_harness/tests/test_gates.py::test_step1_funnel_and_prod_corr_eligibility_with_seen_field_threshold PASSED [ 34%]
wqb_harness/tests/test_gates.py::test_dataset_health_circuit_breakers PASSED [ 37%]
wqb_harness/tests/test_gates.py::test_rank_sign_builders_and_evaluator PASSED [ 39%]
wqb_harness/tests/test_llm_client.py::test_instant_disables_thinking_and_reasoning_enables_thinking PASSED [ 41%]
wqb_harness/tests/test_llm_client.py::test_json_validation_retries_and_raises_clear_error_on_exhaustion PASSED [ 44%]
wqb_harness/tests/test_llm_client.py::test_antigravity_cli_always_passes_disable_slash_commands PASSED [ 46%]
wqb_harness/tests/test_llm_client.py::test_bare_signal_prompt_strips_secondary_metadata PASSED [ 48%]
wqb_harness/tests/test_local_corr.py::test_compute_local_self_corr_perfect_and_independent PASSED [ 51%]
wqb_harness/tests/test_local_corr.py::test_compute_local_self_corr_respects_rolling_years_window PASSED [ 53%]
wqb_harness/tests/test_local_corr.py::test_multichannel_decay_prune_thresholds_and_union PASSED [ 55%]
wqb_harness/tests/test_local_corr.py::test_multichannel_decay_prune_blocks_negative_mirror_while_self_corr_stays_signed PASSED [ 58%]
wqb_harness/tests/test_run_phase2.py::test_run_all_dry_run_end_to_end_succeeds_and_exports_reports PASSED [ 60%]
wqb_harness/tests/test_run_phase2.py::test_cli_rejects_non_multiple_of_4_max_sims PASSED [ 62%]
wqb_harness/tests/test_seed_generator.py::test_seed_generator_strips_metadata_filters_banned_and_low_coverage PASSED [ 65%]
wqb_harness/tests/test_seed_generator.py::test_seed_generator_expands_vector_fields_up_to_3_variants PASSED [ 67%]
wqb_harness/tests/test_storage.py::test_compute_alpha_md5_whitespace_invariant_and_param_sensitive PASSED [ 69%]
wqb_harness/tests/test_storage.py::test_filter_batch_duplicates_allows_up_to_2_and_raises_over_2 PASSED [ 72%]
wqb_harness/tests/test_storage.py::test_90_day_submitted_field_tiers_and_check_allowed PASSED [ 74%]
wqb_harness/tests/test_storage.py::test_wal_mode_os_pnl_and_seed_signals PASSED [ 76%]
wqb_harness/tests/test_storage.py::test_idempotent_phase2_migration_preserves_os_pnl_and_supports_helpers PASSED [ 79%]
wqb_harness/tests/test_wqb_adapter.py::test_exact_4_batch_size_rejects_3_and_5 PASSED [ 81%]
wqb_harness/tests/test_wqb_adapter.py::test_exact_4_multi_simulation_parses_results_and_margin_bps PASSED [ 83%]
wqb_harness/tests/test_wqb_adapter.py::test_prod_corr_lock_enforces_300s_cooldown PASSED [ 86%]
wqb_harness/tests/test_wqb_adapter.py::test_check_prod_correlation_triggers_lock_and_parses_max PASSED [ 88%]
wqb_harness/tests/test_wqb_adapter.py::test_phase1_forbids_submit_alpha_and_allows_mark_blue PASSED [ 90%]
wqb_harness/tests/test_wqb_adapter.py::test_get_operators_caches_to_registry_json PASSED [ 93%]
wqb_harness/tests/test_wqb_adapter.py::test_parse_helpers_handle_dataframe_from_legacy_ace_lib PASSED [ 95%]
wqb_harness/tests/test_wqb_adapter.py::test_sync_os_alphas_populates_pnl_and_field_usage PASSED [ 97%]
wqb_harness/tests/test_wqb_adapter.py::test_authenticate_fast_fails_by_default_and_bridges_persona_when_enabled PASSED [100%]

============================= 43 passed in 7.31s ==============================
```

---

## 3. `run-all --dry-run` 端到端离线演练日志与样例报表路径

执行命令：
```powershell
.\.venv\Scripts\python.exe -m wqb_harness.pipelines.run_phase2 run-all --region USA --delay 1 --universe TOP3000 --dataset fundamental6 --max-sims 16 --max-field-batches 1 --skip-prod-corr --dry-run
```

运行日志摘要（退出码 `0`，0 实盘回测消耗，0 外部 LLM Token 消耗）：
```text
2026-11-30 12:44:31,279 [INFO] wqb_harness.phase2 - === Phase 2 CLI start: command=run-all dry_run=True log=D:\Brian 打工人\wqb_harness\reports\run_20261130_044431.log ===
2026-11-30 12:44:31,400 [INFO] wqb_harness.pipelines.seed_generator - [SeedGen] Batch 1/1 processed (7 clean fields) -> cumulative inserted=6 (dry_run=True)
2026-11-30 12:44:31,400 [INFO] wqb_harness.phase2 - [run-all][1/3 generate-seeds] fields=8->7 raw=4 vec_expanded=3 inserted=6
2026-11-30 12:44:31,590 [INFO] wqb_harness.pipelines.enhancer - [Enhancer] Budget exhausted at tier 1 (spent=12/12); stopping gracefully.
2026-11-30 12:44:31,647 [INFO] wqb_harness.phase2 - [run-all][2/3 enhance] spent=12/16 tiers=[0, 1] promising=11 same_axis_filtered=0 early_stopped=True
2026-11-30 12:44:31,762 [INFO] wqb_harness.pipelines.final_auditor - [Auditor] Budget exhausted during paired Rank/Sign testing.
2026-11-30 12:44:31,776 [INFO] wqb_harness.phase2 - [run-all][3/3 final-audit] loaded=12 local_pass=12 rs_pass=2 ai_reviewed=2 blue=0 rejected=0 total_sims_spent=16/16
```

生成的样例输出文件：
- **Markdown 人工终审报表**：`d:\Brian 打工人\wqb_harness\reports\phase2_review_USA_fundamental6_20261130_044431.md`
- **CSV 结构化报表**：`d:\Brian 打工人\wqb_harness\reports\phase2_review_USA_fundamental6_20261130_044431.csv`
- **结构化运行日志**：`d:\Brian 打工人\wqb_harness\reports\run_20261130_044431.log`

---

## 4. 本地 LLM Provider 适配状态（Step B 前置说明）

本机只读探测结果：
- `WQB_LLM_API_KEY`: 未设置
- `WQB_LLM_BASE_URL`: 未设置
- `WQB_LLM_INSTANT_MODEL` / `WQB_LLM_REVIEW_MODEL`: 未设置
- `OPENAI_API_KEY` / `GEMINI_API_KEY` / `GOOGLE_API_KEY`: 未设置
- `agy` CLI: 未在 `PATH` 中检测到

因此已严格遵循第 0 节协议，**未执行任何实盘回测（Step B）**。待你配置以下任意一种 Provider 凭据并确认后，即可执行受控小额度实盘试跑（`--max-sims 16 --skip-prod-corr`）：

- **方式 A（OpenAI 兼容接口，默认 `provider: openai_compatible`）**：
  - `WQB_LLM_API_KEY`（必填）
  - `WQB_LLM_BASE_URL`（可选，默认 `https://api.openai.com/v1`）
  - `WQB_LLM_INSTANT_MODEL`（可选，覆盖默认 `gpt-4.1`）
  - `WQB_LLM_REVIEW_MODEL`（可选，覆盖默认 `o3-mini`）
- **方式 B（Gemini REST API，加 `--llm-provider gemini`）**：
  - `WQB_LLM_API_KEY` 或 `GEMINI_API_KEY`（必填）
  - `WQB_LLM_INSTANT_MODEL`（例如 `gemini-2.5-flash`，已自动强制 `thinkingBudget=0`）
  - `WQB_LLM_REVIEW_MODEL`（例如 `gemini-2.5-pro`，已自动开启 `thinkingBudget=4096`）
- **方式 C（Antigravity CLI，加 `--llm-provider antigravity_cli`）**：
  - 将 `agy` 可执行文件加入 `PATH`（代码已硬编码附加 `--print --print-timeout=0s --disable-slash-commands`）。

---

## 5. 工程细节与待架构师确认事项

1. **原规格书 2.1 YAML 导出格式微修复**：Google Docs 导出 Markdown 时 `base_url_env: "WQB_LLM_BASE_URL"` 一行被表格符打断（`|---|---|"WQB_LLM_BASE_URL"`），已在 `config/settings.yaml` 中还原为标准键 `base_url_env: "WQB_LLM_BASE_URL"`。
2. **`run-all` 总预算分配策略**：为防止 `enhance` 在 `--max-sims 16` 下把全部 16 额度耗尽导致 `final-audit` 无法运行成对 Rank/Sign，`run-all` 在 `max_sims >= 8` 时为 `enhance` 分配上限 `max_sims - 4`、预留至少 4 额度给 `final-audit`（且 `enhance` 未用完的额度自动滚入 `final-audit`，总计严格 `<= --max-sims`）。
3. **绝对安全红线确认**：全代码库无任何 `submit_alpha` 暴露或调用，最高平台操作止步于 `mark_alpha_blue`；未提前实现任何 Phase 3 模块（LanceDB / FastMCP / 多轮进化 Agent）。
