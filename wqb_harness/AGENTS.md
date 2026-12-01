# WQB Alpha Harness — Agent Handbook

## 1. Single-Trunk State Machine
All mining flows converge on one trunk in `wqb_state.db` (`alphas_record.status`):
1. **Explore (QUICK)**: `compile-seeds` / `compile-spec` -> `run-wave --sim-mode QUICK` -> `QUICK_SIMULATED` / `QUICK_CANDIDATE`.
2. **Sweep & Evolve**: `settings-sweep --state-file` (`universe -> neutralization -> decay`) + `prepare-optimize` / `evolve-payout` + `compress-expr`.
3. **Promote & Verify (FULL)**: `promote-quick` -> `run-wave` (`FULL`, 0-FAIL) -> `PROMISING` (computes `dsr`, `portfolio_score`, `family_id`, `slot_type`).
4. **Audit**: `prepare-audit` / `ingest-audit` (`FinalAuditor`: dead-alpha filter, `PPAC <= 0.50` for `PPA`, `DSR`, Rank/Sign, live `ProdCorr < 0.70`) -> `PENDING_REVIEW`.
5. **Rank & Submit**: `rank-payout --require-audited` -> `submit-alpha --i-authorize-submit` (pre-checks + `regular.description` PATCH + `POST /submit`) -> `APPROVED` -> `distill`.

## 2. 3+1 Slot Routing & Lesson 61
- `PPA`: `delay=1`, `ppa_calls <= 8`, `fields <= 3`.
- `PURE_ATOM` / `PYRAMID_RA`: D1 regular/pyramid must keep `ops > 8 or fields > 3` (`expression_gate` enforces).
- `SUPER_ALPHA`: orthogonal ACTIVE regular alpha combination.
- Run `handoff --write` before ending a session to persist 30d `S_A/S_P/S_H`, `ATOM_RECOVERY_PRIORITY`, and inflight state.

## 3. Hard Redlines
- `WQBAdapter` NEVER exposes `submit_alpha`. Only `submit-alpha --i-authorize-submit` submits live.
- Exact-4 batching (`simulation.exact_batch_size = 4`); AST-repaired expressions only.
- Never fabricate `prod_corr = 0.0` on empty payloads; never reuse unprobed/incomplete dataset snapshots; never mutate `dataset_id` names.
- Never stack nonlinear weapons (`cauchy`, `uniform`, `winsorize` stacking forbidden).

## 4. Knowledge & Continuity
- Sync KB & GDrive lessons (`kb_sync`, `gdrive` skill) before major strategy shifts; keep `AGENTS.md <= 3072` bytes.
