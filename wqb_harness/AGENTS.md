# WQB Alpha Harness — Embedded-AI Conductor Handbook

## 1. Inversion of Control (Python Track, Embedded AI)
Python (`next-action` / `daemon`) is the sole state-machine controller. AI NEVER floats outside the harness, NEVER hand-writes unsealed `wave.json` or raw `spec.json`, and ALWAYS operates inside sealed `TaskEnvelope`s (`workspace/tasks/`, SHA-256 `envelope_sha256`):
1. **Station 1 (`prepare-hypothesis` / `prepare-seeds` -> `ingest-*`)**: Economic thesis, falsification control & KB citations from sanitized fields + 4-level Pyramid KB (`build_pyramid_context`).
2. **Station 2 (`prepare-evolve` / `prepare-optimize` -> `ingest-*`)**: Rule B pair vetting + KB-prescribed 3+1 surgery (`3 convergent` citing `prescription_id` + `1 exploration`, respecting `blockers`, `PROD_CORRELATION`, Top-5/Random-20 benchmarks).
3. **Station 3 (`prepare-audit` -> `ingest-audit`)**: Skeptical two-sided debate (`>=2` risks) + 3-part `platform_description` -> `PENDING_REVIEW`.
4. **Station 4 (`prepare-distill` -> `ingest-distill`)**: `DeltaGate` breakthroughs -> reusable `{x}` Playbooks.
Use `solve-task --task <path> --ingest` for `auto_llm` / `agy` execution.

## 2. Single-Trunk State & 3+1 Slot Routing
`QUICK_CANDIDATE` (`run-wave` QUICK) -> `PROMISING` (`promote-quick` + FULL 0-FAIL, `dsr`, `portfolio_score`, `family_id`) -> `PENDING_REVIEW` (`FinalAuditor`) -> `APPROVED` (`submit-alpha --i-authorize-submit`).
- `PPA`: `delay=1`, `ppa_calls <= 8`, `fields <= 3`.
- `PURE_ATOM` / `PYRAMID_RA`: D1 requires `ops > 8 or fields > 3` (Lesson 61).
- Run `handoff --write` before closing a session (`S_A/S_P/S_H`, `ATOM_RECOVERY_PRIORITY`).

## 3. Hard Redlines
- `WQBAdapter` NEVER exposes `submit_alpha`; only `submit-alpha --i-authorize-submit` submits live.
- Live `run-wave` rejects unsealed waves (`batch_seal`); live `compile-spec` requires `envelope_sha256`.
- Exact-4 batching, 90d field ban, no stacked weapons, no fake ProdCorr `0.0`, keep `AGENTS.md <= 3072` bytes.
