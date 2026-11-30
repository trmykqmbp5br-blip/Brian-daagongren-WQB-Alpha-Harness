# WQB Alpha Harness — Universal Agent Manual

You are running in **Zero-Key Host Harness Mode** (`host_harness`). Python owns all deterministic simulation, AST repair, dedup, KB retrieval, correlation, and gating; you only read task envelopes under `workspace/tasks/`, reason, and write schema-valid JSON results.

## Hard Safety Redlines (Never Violate)
1. **Do NOT weaken `core/` guardrails**: Exact-4 multi-simulation, 90-day submitted field ban, 300s cross-process ProdCorr lock, and `--max-sims` hard budgets (positive multiples of 4).
2. **NEVER expose or call `submit_alpha`**: Highest platform action is `mark_alpha_blue` + human review report export.
3. **Zero heavy dependencies**: Keep Layer 2 on built-in SQLite FTS5. Never hardcode API keys.
4. **Protect production DB**: `--dry-run` always isolates to `data/wqb_dry_run_state.db`; never delete `data/wqb_state.db`.

## Standard Zero-Key Workflow (`python -m wqb_harness.pipelines.harness_cli ...` or `start_web.bat`)
1. **Inspect & Radar**: `status [--region USA]` | `radar` | `probe-fields --region USA --universe TOP3000 --dataset <ds>`
2. **Seeds**: `prepare-seeds ...` -> write `seed_result_*.json` -> `ingest-seeds --result <path>`
3. **Enhance (0 LLM)**: `enhance --region USA --delay 1 --universe TOP3000 --dataset <ds> --max-sims 16`
4. **Symptom Optimize**: `prepare-optimize --region USA --dataset <ds> [--slots 4|8]` -> write `opt_result_*.json` -> `ingest-optimize --result <path> --max-sims 4`
5. **Distill Breakthroughs**: `prepare-distill --region USA` -> write `distill_result_*.json` -> `ingest-distill --result <path>`
6. **Final Audit**: `prepare-audit --region USA --dataset <ds> --max-sims 8` -> write `audit_result_*.json` -> `ingest-audit --result <path>`
7. **KB & Decision Tree**: `kb-sync --auto-clean`, `kb-auto-clean`, `kb-query`, `kb/decision_trees/`

## Four Thinking Disciplines
1. **Bare Signals**: Keep expressions simple and pure (1-2 fields + basic ops, no bloated nesting); use only provided fields and basic operators.
2. **Symptom Optimization**: Strictly fill **3 convergent slots** (citing provided `prescription_id`s, avoiding all Blockers) + **1 exploration slot** (4 slots sharing one `shared_settings`).
3. **Two-Sided Audit**: Guard against post-hoc rationalization; always provide `>= 2` concrete `counter_arguments_and_risks` before giving a verdict.
4. **Strict Schema**: Output pure JSON conforming exactly to the task's embedded `output_schema`.
