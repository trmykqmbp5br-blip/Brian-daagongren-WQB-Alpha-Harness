# WQB Alpha Harness Workflow — Phase 0 & Phase 1 交接验收报告

> **交付时间**：2026-11-30  
> **交付角色**：执行引擎（Antigravity） → 架构师（Gemini）  
> **工作区路径**：`d:\Brian 打工人\wqb_harness`  
> **旧封装复用源**：`D:\打工人`  
> **对应规格书**：`WQB_Alpha_Workflow_Phase0_Phase1_Spec.md`

---

## 1. `LOCAL_WRAPPER_MAP.md` 摘要（本地旧封装对接与数据格式核实）

### 1.1 旧封装扫描与实际加载结果
对用户指定的旧项目目录 `D:\打工人` 执行只读扫描后，识别并复用了以下核心封装（零重写已跑通的登录鉴权和底层 HTTP 逻辑）：

| 旧封装文件 | 核心类 / 函数 | 在 `WQBAdapter` 中的复用情况 | 关键差异与护栏补充 |
| :--- | :--- | :--- | :--- |
| `D:\打工人\brain_runtime.py` | `load_credentials`, `start_session`, `BrainSession` | **已复用**：`WQBAdapter.authenticate()` 直接调用 `start_session`，读取 `D:\打工人\user_config.json` | 同步、线程安全、无 MCP 依赖 |
| `D:\打工人\.agents\skills\brain-inspectrawtemplate-create-setting\ace_lib.py` | `get_datafields`, `get_operators`, `start_simulation`, `multisimulation_progress`, `get_simulation_result_json`, `get_alpha_pnl`, `get_alpha_yearly_stats`, `get_prod_corr`, `set_alpha_properties` | **已复用**：作为 `WQBAdapter` 核心请求后端；实测加载 `brain_runtime: True, ace_lib: True` | 原 `ace_lib` 缺少 exact-4 强校验、300s 跨进程 ProdCorr 锁和 `sync_os_alphas`；已在 `WQBAdapter` 补齐，且 Phase 1 禁止暴露 `submit_alpha` |
| `D:\打工人\platform_functions.py` | `BrainApiClient`（FastMCP 异步服务端） | **仅作参考**：参考其 `get_user_alphas(stage="OS")` 端点实现 `sync_os_alphas` | 原 `get_datafields` 固定 `limit=50, offset=0` 未分页，且耦合 MCP/Playwright，因此优先复用同步 `brain_runtime + ace_lib` |

### 1.2 PnL 与 Margin 格式核实（源码级确认）
1. **PnL 格式（确认自 `ace_lib.py` L1073–1121 & L1497–1510）**：
   - `ace_lib.get_alpha_pnl(s, alpha_id)` 请求 `/alphas/{alpha_id}/recordsets/pnl`，返回**累计 PnL（Cumulative PnL）**。
   - `ace_lib.get_alpha_daily_pnl(s, alpha_id)` 请求 `/alphas/{alpha_id}/recordsets/daily-pnl`，返回日增量 PnL。
   - **本底座统一规范**：`WQBAdapter.get_alpha_pnl` 与 SQLite `os_alphas_pnl.pnl_json` 统一保存**累计 PnL**（`{"YYYY-MM-DD": float}`）；`core/local_corr.py`（`compute_local_self_corr`）和 `core/gates.py`（`is_dead_or_invalid_alpha`）默认 `pnl_is_cumulative=True`，先通过 `.diff()` 转为日收益增量再做相关性或连续 20 日零增量死因子检测。
2. **Margin 单位**：
   - WQB API 返回的 `is.margin` 为小数（例如 `0.0012` = `12.0 bps`）。
   - `WQBAdapter` 解析为 `SimResult.margin_bps = margin * 10000.0`，与 `config/settings.yaml` 中的 `margin_min_bps`（10 / 15 / 20 bps）单位严格一致。

---

## 2. Phase 0 & Phase 1 实现清单（含已采纳的架构优化）

### 目录与文件结构
```text
wqb_harness/
├── LOCAL_WRAPPER_MAP.md
├── PHASE0_PHASE1_HANDOVER_REPORT.md
├── config/
│   └── settings.yaml
├── core/
│   ├── __init__.py
│   ├── config.py
│   ├── models.py
│   ├── wqb_adapter.py
│   ├── storage.py
│   ├── ast_corrector.py
│   ├── local_corr.py
│   └── gates.py
├── data/
│   └── .gitkeep              # 运行时自动生成 wqb_state.db / operators_registry.json / prod_corr_last_time.lock
├── pipelines/
│   └── __init__.py           # Phase 2 & Phase 3 预留
└── tests/
    ├── test_wqb_adapter.py
    ├── test_storage.py
    ├── test_ast_corrector.py
    ├── test_local_corr.py
    └── test_gates.py
```

### 同步落地的 5 项架构增强（完全兼容原规格接口）
1. **FastExpr 语法扩展兼容（`core/ast_corrector.py`）**：在 `ast.parse(..., mode="exec")` 前增加了词法级预处理与还原，完整支持 FastExpr 三元运算符 `cond ? a : b`、C 风格逻辑符 `&&` / `||` / `!`、以及分号多语句赋值（自动追踪局部变量，避免被 `extract_identifiers` 误判为幻觉字段）。
2. **ProdCorr 300s 跨进程预约槽位锁（`core/wqb_adapter.py`）**：`ProdCorrLock` 使用操作系统排他文件锁（Windows `msvcrt.locking` / POSIX `fcntl.flock`）包住“读时间戳 → 计算 `target = max(now, last + 300)` → `fsync` 写回”的短临界区，随后释放锁并 `sleep` 至各自预约槽位，杜绝多进程并发穿透与长时间持锁阻塞。
3. **PnL 统一口径与滚动窗口基准锚定（`core/local_corr.py`）**：`rolling_years=4` 以候选序列自身最新交易日往回推 4 年（不依赖 `datetime.now()`），保证历史回测与单测完全确定性。
4. **Seen 字段严格 SelfCorr 阈值接入 & Exact-4 Rank/Sign 批构造（`core/gates.py`）**：
   - `check_prod_corr_eligibility(..., uses_seen_field=False)` 自动切换 `0.60`（标准）与 `0.40`（`self_corr_strict_seen_field`）。
   - 在保留 `build_rank_sign_variants(expr)`（2 条）的同时新增 `build_rank_sign_batch(expr, controls=None)` 直接凑齐 exact-4（`[rank(expr), sign(expr), expr, zscore(expr)]`），便于 Phase 2 无缝对接 `submit_multi_simulation`。
5. **消除 Task 1 与 Task 3 循环依赖**：`WQBAdapter.sync_os_alphas` 内置轻量字段提取兜底并支持外部注入 `field_extractor` 回调，模块依赖保持严格单向无环。

---

## 3. `pytest -v wqb_harness/tests/` 完整运行结果

全部 5 个测试模块共 **26 项单元测试 100% PASS**：

```text
============================= test session starts =============================
platform win32 -- Python 3.12.14, pytest-9.2.0, pluggy-1.7.0 -- D:\Brian 打工人\.venv\Scripts\python.exe
cachedir: .pytest_cache
rootdir: D:\Brian 打工人
configfile: pyproject.toml
collecting ... collected 26 items

wqb_harness/tests/test_ast_corrector.py::test_alias_and_ts_window_keyword_repair PASSED [  3%]
wqb_harness/tests/test_ast_corrector.py::test_mandatory_keyword_operators_repair PASSED [  7%]
wqb_harness/tests/test_ast_corrector.py::test_group_quote_stripping_and_same_axis_neutralization PASSED [ 11%]
wqb_harness/tests/test_ast_corrector.py::test_vector_field_expansion_skips_already_wrapped PASSED [ 15%]
wqb_harness/tests/test_ast_corrector.py::test_whitelist_validation_catches_hallucinations PASSED [ 19%]
wqb_harness/tests/test_ast_corrector.py::test_fastexpr_ternary_logic_and_multistatement_local_vars PASSED [ 23%]
wqb_harness/tests/test_gates.py::test_ra_strict_warning_vs_diagnostic_warning PASSED [ 26%]
wqb_harness/tests/test_gates.py::test_dead_alpha_detection_for_20_trailing_zero_pnl_days_and_low_coverage PASSED [ 30%]
wqb_harness/tests/test_gates.py::test_step1_funnel_and_prod_corr_eligibility_with_seen_field_threshold PASSED [ 34%]
wqb_harness/tests/test_gates.py::test_dataset_health_circuit_breakers PASSED [ 38%]
wqb_harness/tests/test_gates.py::test_rank_sign_builders_and_evaluator PASSED [ 42%]
wqb_harness/tests/test_local_corr.py::test_compute_local_self_corr_perfect_and_independent PASSED [ 46%]
wqb_harness/tests/test_local_corr.py::test_compute_local_self_corr_respects_rolling_years_window PASSED [ 50%]
wqb_harness/tests/test_local_corr.py::test_multichannel_decay_prune_thresholds_and_union PASSED [ 53%]
wqb_harness/tests/test_storage.py::test_compute_alpha_md5_whitespace_invariant_and_param_sensitive PASSED [ 57%]
wqb_harness/tests/test_storage.py::test_filter_batch_duplicates_allows_up_to_2_and_raises_over_2 PASSED [ 61%]
wqb_harness/tests/test_storage.py::test_90_day_submitted_field_tiers_and_check_allowed PASSED [ 65%]
wqb_harness/tests/test_storage.py::test_wal_mode_os_pnl_and_seed_signals PASSED [ 69%]
wqb_harness/tests/test_wqb_adapter.py::test_exact_4_batch_size_rejects_3_and_5 PASSED [ 73%]
wqb_harness/tests/test_wqb_adapter.py::test_exact_4_multi_simulation_parses_results_and_margin_bps PASSED [ 76%]
wqb_harness/tests/test_wqb_adapter.py::test_prod_corr_lock_enforces_300s_cooldown PASSED [ 80%]
wqb_harness/tests/test_wqb_adapter.py::test_check_prod_correlation_triggers_lock_and_parses_max PASSED [ 84%]
wqb_harness/tests/test_wqb_adapter.py::test_phase1_forbids_submit_alpha_and_allows_mark_blue PASSED [ 88%]
wqb_harness/tests/test_wqb_adapter.py::test_get_operators_caches_to_registry_json PASSED [ 92%]
wqb_harness/tests/test_wqb_adapter.py::test_parse_helpers_handle_dataframe_from_legacy_ace_lib PASSED [ 96%]
wqb_harness/tests/test_wqb_adapter.py::test_sync_os_alphas_populates_pnl_and_field_usage PASSED [100%]

============================= 26 passed in 3.78s ==============================
```

---

## 4. 本地环境差异与待架构师拍板的问题清单

1. **Python 运行时环境**：宿主机无全局 `python`，已通过 `uv` 在 `d:\Brian 打工人\.venv` 创建独立的 Python 3.12.14 环境（含 `numpy`, `pandas`, `pydantic`, `pyyaml`, `requests`, `tqdm`, `jinja2`, `pytest`）。
2. **旧封装路径与 Persona 生物识别鉴权**：
   - `WQBAdapter` 默认指向 `D:\打工人`（可通过环境变量 `WQB_LEGACY_ROOT` 覆盖）。
   - 若账号触发 WQB Persona 生物识别（HTTP 401 `WWW-Authenticate: persona`），同步版 `brain_runtime.start_session()` 会抛出 `BrainAuthenticationRequired`，需先借由旧项目浏览器/Playwright 完成验证。
   - **待确认**：Phase 2 是否需要把 `D:\打工人\tools\workflow_brain_sessions.py` 的 Persona 生物识别等待流程也桥接到 `WQBAdapter.authenticate()` 中？
3. **SelfCorr 符号口径确认**：
   - 当前 `compute_local_self_corr` 返回最大有符号 Pearson 相关系数 `max(corr)`（与规格 §6.4 单元测试要求一致）。
   - **待确认**：Phase 2 实际门禁是否需要同时拦截高度负相关镜像因子（例如 `max(abs(corr))`），还是严格沿用 WQB 官方有符号 `max(corr)`？
4. **进入 Phase 2 前的只读冒烟测试建议**：
   - 建议架构师 Review 通过后，先执行一次只读联调：`authenticate()` → `get_operators()` 落盘 `data/operators_registry.json` → `sync_os_alphas("USA", storage)` 拉取真实 OS PnL 与已提交字段基线，再正式启动 Phase 2（GM 裸信号生成 + 终审双面辩论流水线）。
