# WQB Alpha Harness — Universal Agent Manual

Primary workflow: **unattended daemon** (`harness_cli daemon`, durable `job_queue`); CLI is secondary. AI envelopes auto-solve (`harness.mode: auto_llm`); humans only approve/reject on the Web 待确认 page. See `../实验交接文档.md` (current experiment runbook); `../改进实施交接文档.md` is the archived implementation plan. Python owns deterministic sim/repair/dedup/KB/corr/gating and the single metric `portfolio_score` (ΔSharpe).

## Hard Safety Redlines (Never Violate)
1. **Do NOT weaken `core/` guardrails**: Exact-4 multi-simulation, 90-day submitted field ban, 300s cross-process ProdCorr lock, and `--max-sims` hard budgets (positive multiples of 4).
2. **NEVER expose or call `submit_alpha`**: Highest platform action is `mark_alpha_blue` + human review report export.
3. **Zero heavy dependencies**: Keep Layer 2 on built-in SQLite FTS5. Never hardcode API keys.
4. **Protect production DB**: `--dry-run` always isolates to `data/wqb_dry_run_state.db`; never delete `data/wqb_state.db`. Schema changes must be idempotent and backup first (T00).
5. **No plaintext secrets**: never commit credentials/cookies/tokens; test fixtures must scrub e-mails to `***@***`.
6. **Online authorization required**: live quota-consuming commands need explicit user approval; mark live network tests `@pytest.mark.live` (skipped by default).
7. **Human review only**: passing audit sets `PENDING_REVIEW`, never auto-blue; approval is done by a human on the review page.
8. **Git versioning is the only backup**: After ANY code/config/doc modification, commit and push to the private remote (`origin/master`) in a small, single-purpose commit before finishing — version history lives in git, not in local backups. Do NOT create local backups (the daily `backup` job is intentionally disabled; the `kb/` directory is local-only and excluded by `.gitignore`). Never commit `kb/`, credentials, cookies, tokens, or plaintext secrets. If a change cannot be pushed, report the blocker explicitly.

## Standard Zero-Key Workflow (`python -m wqb_harness.pipelines.harness_cli ...` or `start_web.bat`)
1. **Inspect & Radar**: `status [--region USA]` | `radar` | `probe-fields --region USA --universe TOP3000 --dataset <ds>`
2. **Seeds**: `prepare-seeds ...` -> write `seed_result_*.json` -> `ingest-seeds --result <path>`
3. **Enhance (0 LLM)**: `enhance --region USA --delay 1 --universe TOP3000 --dataset <ds> --max-sims 16`
4. **Symptom Optimize**: `prepare-optimize --region USA --dataset <ds> [--slots 4|8]` -> write `opt_result_*.json` -> `ingest-optimize --result <path> --max-sims 4`
5. **Distill Breakthroughs**: `prepare-distill --region USA` -> write `distill_result_*.json` -> `ingest-distill --result <path>`
6. **Final Audit**: `prepare-audit --region USA --dataset <ds> --max-sims 8` -> write `audit_result_*.json` -> `ingest-audit --result <path>`
7. **KB & Decision Tree**: `kb-sync --auto-clean`, `kb-auto-clean`, `kb-query`, `kb/decision_trees/`. The weekly `kb_sync` job also rebuilds theme-grouped digest volumes into `kb_drive_export/` (user adds that folder to Google Drive sync); raw notes are never placed there. Rules: 350k-400k chars per file, cut only at document boundaries; `00_core_rules.md` holds decision_trees/playbooks/blockers for easy selection, forum_insights fills subsequent volumes in order. Manual rebuild: `python -m wqb_harness.pipelines.kb_digest`.

## Four Thinking Disciplines
1. **Bare Signals**: Keep expressions simple and pure (1-2 fields + basic ops, no bloated nesting); use only provided fields and basic operators.
2. **Symptom Optimization**: Strictly fill **3 convergent slots** (citing provided `prescription_id`s, avoiding all Blockers) + **1 exploration slot** (4 slots sharing one `shared_settings`).
3. **Two-Sided Audit**: Guard against post-hoc rationalization; always provide `>= 2` concrete `counter_arguments_and_risks` before giving a verdict.
4. **Strict Schema**: Output pure JSON conforming exactly to the task's embedded `output_schema`.

## Google Drive code mirror (for Gemini web analysis)
`.git/hooks/post-commit` and `post-merge` auto-mirror code+docs (no DBs, no `kb/`, no venv) to `G:\我的云端硬盘\wqb_harness_sync` after every commit/merge. Core logic: `scripts/gdrive_sync.py`. Hooks live in `.git/hooks` (not tracked by git) — after cloning on a new machine, reinstall with `python scripts/gdrive_sync.py --install`. Sync failures never block a commit. Manual one-off: `python scripts/gdrive_sync.py`.
