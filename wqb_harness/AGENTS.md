# WQB Alpha Harness — Embedded-AI Conductor Handbook

## 1. Inversion of Control (Python Track, Embedded AI)
Python (`next-action` / `daemon`) is the sole state-machine controller. AI NEVER floats outside the harness, NEVER hand-writes unsealed `wave.json` or raw `spec.json`, and ALWAYS operates inside sealed `TaskEnvelope`s (`workspace/tasks/`, SHA-256 `envelope_sha256`):
1. **Station 1 (`prepare-hypothesis` / `prepare-seeds` -> `ingest-*`)**: economic thesis, falsification rule, KB citations from sanitized fields + Pyramid KB + RELAY 60-line feedback. `custom_templates` supports `{name: template}`.
2. **Station 2 (`prepare-evolve` / `prepare-optimize` -> `ingest-*`)**: Rule B pair vetting + KB-prescribed 3+1 / 6+2 surgery (`convergent` citing `prescription_id` + `exploration`, honouring `blockers`, FRESH `prod_corr`, Top-5/Random-20 benchmarks).
3. **Station 3 (`prepare-audit` -> `ingest-audit`)**: two-sided skeptical debate (`>=2` risks) + **pre-submit redundancy ablation** (`compress-expr`, drop non-essential ops/fields before sign-off) + 3-part `platform_description` -> `PENDING_REVIEW`.
4. **Station 4 (`prepare-distill` -> `ingest-distill`)**: evidence-backed `DeltaGate` breakthroughs (`alpha_id`) -> reusable `{x}` Playbooks.
Use `solve-task --task <path> --ingest` for `auto_llm` / `agy` execution.

## 2. Single-Trunk State & Ops Toolkit
`QUICK_CANDIDATE` (`run-wave` QUICK / `QUICK_AMPLIFY`) -> `PROMISING` (`promote-quick` + FULL 0-FAIL, `dsr`, `portfolio_score`, `family_id`) -> `PENDING_REVIEW` (`FinalAuditor` + ablation) -> `APPROVED` (`submit-alpha --i-authorize-submit`).
- **Ops**: `sync-quota`, `submit-ledger` (account-wide 4 Regular + 1 Super / US-Eastern day), `rank-payout` (MWIS `abs(corr)`), `osmosis-plan`, `replace-radar`, `handoff --write` (`S_A/S_P/S_H`, `ATOM_RECOVERY_PRIORITY`).
- **Detailed rules (load on demand)**: every threshold lives in `config/settings.yaml` (single source of truth). Read `kb/rules/` on demand: PPA+ATOM dual tags, Pyramid 3-per-bucket diversity, expression hygiene, `decay` vs `ts_mean`, `maxTrade`, AQP descriptions, operator-diversity N>=3, GLB specifics.

## 3. Hard Redlines
- `WQBAdapter` NEVER exposes `submit_alpha`; only `submit-alpha --i-authorize-submit` submits live (gated by Genius Net-Impact, non-null `margin`, `prod_corr` TTL<=24h re-checked by the daemon on expiry, and the account-wide daily ledger; uncertain POSTs stay `AMBIGUOUS` — NEVER blindly retry).
- Live `run-wave` rejects unsealed waves (`batch_seal`); live `compile-spec` requires `envelope_sha256`.
- Multi-sim batching per `settings.yaml` (`2..10`: `10` single regions, `4-5` `GLB`; never single-sim), 90d field ban, no stacked weapons, no fake ProdCorr `0.0`, keep `AGENTS.md <= 3072` bytes.
- **Lesson 61**: a D1 alpha with `unique_ops <= 8` AND `non_group_fields <= 3` is force-routed to Power Pool and returns **HTTP 403** once the daily PPA quota is gone — non-PPA slots must exceed one of them (count UNIQUE ops, not calls; grouping fields are exempt).
