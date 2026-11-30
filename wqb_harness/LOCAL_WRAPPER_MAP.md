# LOCAL_WRAPPER_MAP.md

> Generated in **Step 0** of `WQB_Alpha_Workflow_Phase0_Phase1_Spec.md`.
> Read-only scan of existing legacy WQB wrapper at `D:\打工人`.

## 1. Existing Legacy Wrapper Inventory (`D:\打工人`)

| File Path | Key Class / Functions | Role in Legacy Project | Notes / Gaps Identified |
| :--- | :--- | :--- | :--- |
| `D:\打工人\brain_runtime.py` | `load_credentials(path=None)`, `start_session(path=None, *, credentials=None) -> BrainSession`, `BrainSession(requests.Session)` | Production-verified synchronous WQB authentication & session management reading `D:\打工人\user_config.json` | Clean, zero-MCP-dependency, thread-safe `_relogin_lock`, no home-secret writes. **Primary auth/session backend reused by `WQBAdapter`.** |
| `D:\打工人\.agents\skills\brain-inspectrawtemplate-create-setting\ace_lib.py` | `get_datafields`, `get_operators`, `start_simulation`, `multisimulation_progress`, `get_simulation_result_json`, `get_alpha_pnl`, `get_alpha_daily_pnl`, `get_alpha_yearly_stats`, `get_prod_corr`, `set_alpha_properties`, `check_session_and_relogin` | Full synchronous WQB REST wrapper operating on `requests.Session` / `BrainSession` | Paginated `get_datafields`, built-in `Retry-After` handling, no `mcp`/`bs4` deps. Missing: exact-4 guard, 300s ProdCorr cross-process lock, `sync_os_alphas` (`/users/self/alphas`). |
| `D:\打工人\platform_functions.py` | `BrainApiClient` (`authenticate`, `ensure_authenticated`, `get_datafields`, `get_operators`, `get_alpha_details`, `get_alpha_pnl`, `get_user_alphas`, `get_production_correlation`, `check_correlation`, `set_alpha_properties`, `get_alpha_yearly_stats`), `create_multi_simulation` | Async FastMCP server wrapper (also supports biometric login via Playwright) | Heavy MCP/Playwright deps; `get_datafields` is fixed `limit=50, offset=0` (unpaginated); `create_multi_simulation` allows 2–8 (not exact-4); no 300s ProdCorr lock. Its `/users/self/alphas?stage=OS` pattern is used as reference for `sync_os_alphas`. |
| `D:\打工人\tools\workflow_brain_sessions.py` | `BrainSessionProvider` (`create_session`, `complete_biometric`, `get_session`, `relogin`) | In-memory web-app session registry wrapping `brain_runtime.load_credentials` | Optional biometric workflow reference. |

---

## 2. Capability Mapping to `WQBAdapter` (§4.1)

| `WQBAdapter` Method | Status | Legacy Delegation Target | Wrapper Additions / Guardrails in `core/wqb_adapter.py` |
| :--- | :--- | :--- | :--- |
| `authenticate() -> bool` | **REUSED** | `brain_runtime.start_session(path=<legacy_root>/user_config.json)` | Reuses existing credentials & `BrainSession` without rewriting auth logic. Also supports injected mock/session for offline testing. |
| `get_datafields(region, delay, universe, dataset_id) -> list[dict]` | **REUSED** | `ace_lib.get_datafields(session, instrument_type="EQUITY", region=..., delay=..., universe=..., dataset_id=..., data_type="ALL")` | Normalizes DataFrame/list output into consistent `list[dict]` containing `id`, `description`, `type` (`MATRIX`/`VECTOR`/`GROUP`), `coverage`, etc. (Unlike `platform_functions.get_datafields`, `ace_lib` properly paginates all fields.) |
| `get_operators() -> list[dict]` | **REUSED + CACHED** | `ace_lib.get_operators(session)` | Adds persistent JSON caching to `wqb_harness/data/operators_registry.json` (and reads cache when `use_cache=True`). |
| `submit_multi_simulation(expressions, shared_settings) -> list[SimResult]` | **REUSED + GUARDED** | `ace_lib.start_simulation` + `ace_lib.multisimulation_progress` + `ace_lib.get_simulation_result_json` + `ace_lib.get_alpha_pnl` + `ace_lib.get_alpha_yearly_stats` | **Enforces hard Exact-4 rule**: raises `BatchSizeError` if `len(expressions) != 4` (never degrades to single sim). Converts WQB decimal `is.margin` to `margin_bps = margin * 10000`. |
| `get_alpha_pnl(alpha_id) -> dict[str, float]` | **REUSED** | `ace_lib.get_alpha_pnl(session, alpha_id)` | Parses DataFrame/JSON from `/alphas/{alpha_id}/recordsets/pnl` into `{YYYY-MM-DD: float}`. |
| `sync_os_alphas(region, storage) -> int` | **TO_IMPLEMENT (built on reused `BrainSession`)** | Uses authenticated `BrainSession` (`GET /users/self/alphas?stage=OS&status=ACTIVE&region=...` modeled after `platform_functions.BrainApiClient.get_user_alphas`) + `ace_lib.get_alpha_pnl` | Incrementally pulls user ACTIVE OS alphas (skipping already-cached IDs unless `force_refresh=True`), stores cumulative PnL in `os_alphas_pnl`, and extracts datafields into `submitted_field_usage`. |
| `check_prod_correlation(alpha_id) -> float` | **REUSED + LOCKED** | `ace_lib.get_prod_corr(session, alpha_id)` (or direct `/alphas/{alpha_id}/correlations/prod` fallback) | **Adds `ProdCorrLock` (300s cross-process file lock)** on `wqb_harness/data/prod_corr_last_time.lock` using OS-level exclusive lock (`msvcrt` on Windows / `fcntl` on POSIX) + reserve-slot timestamp. |
| `mark_alpha_blue(alpha_id, description) -> bool` | **REUSED** | `ace_lib.set_alpha_properties(session, alpha_id, color="BLUE", regular_desc=description)` | Sets `color="BLUE"` and description only. **Phase 1 Safety Lock**: `submit_alpha` is intentionally NOT exposed on `WQBAdapter`. |

---

## 3. PnL & Margin Format Verification (Confirmed from Legacy Code)

1. **PnL Format (`ace_lib.py` L1073–1121 & L1497–1510)**:
   - `ace_lib.get_alpha_pnl(s, alpha_id)` queries `/alphas/{alpha_id}/recordsets/pnl` and returns **Cumulative PnL** (indexed by `date`, column `pnl`).
   - `ace_lib.get_alpha_daily_pnl(s, alpha_id)` queries `/alphas/{alpha_id}/recordsets/daily-pnl` and returns daily incremental PnL.
   - `platform_functions.BrainApiClient.get_alpha_pnl(alpha_id)` also queries `/alphas/{alpha_id}/recordsets/pnl` (**Cumulative PnL**).
   - **Standardization in `wqb_harness`**:
     - `WQBAdapter.get_alpha_pnl` and `os_alphas_pnl.pnl_json` store **Cumulative PnL** (`{"YYYY-MM-DD": float}`).
     - `core/local_corr.py` (`compute_local_self_corr`, `multichannel_decay_prune`) and `core/gates.py` (`is_dead_or_invalid_alpha`) default to `pnl_is_cumulative=True` and apply `.diff()` to convert cumulative PnL to daily incremental returns before Pearson correlation or trailing-zero dead-alpha detection.
2. **Margin Unit**:
   - WQB API `is.margin` is a decimal fraction (e.g., `0.0012` = 12.0 bps).
   - `WQBAdapter` normalizes `SimResult.margin_bps = margin * 10000.0` (consistent with `settings.yaml` `margin_min_bps`).
