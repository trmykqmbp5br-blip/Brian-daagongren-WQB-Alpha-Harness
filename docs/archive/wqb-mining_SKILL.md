---
name: wqb-mining
description: Zero-exploration runbook for WorldQuant BRAIN alpha mining (挖因子 / 挖矿) in this workspace. Activate immediately when the user asks to mine alphas, select datasets, design bare signals, run stepwise settings sweeps, compress operators, check portfolio rho_bar / ProdCorr, or rank payout candidates — without reading repo source code.
---

# WQB Alpha Mining Runbook (Embedded-AI Harness v3)

Use `"d:\Brian 打工人\.venv\Scripts\python.exe"` with `-m wqb_harness.pipelines.harness_cli`.
**Rule 0 (No Free-Floating AI)**: NEVER hand-craft unsealed `wave.json` or raw `spec.json` outside `workspace/tasks/`. Let Python drive via `next-action` and sealed `TaskEnvelope`s.

> **Authoritative source is `wqb_harness/AGENTS.md`** (trunk flow, ops, redlines). This file is the
> step-by-step runbook; `kb/rules/` holds the forum-level detail. When a flag below disagrees with
> `--help`, `--help` wins — verify before scripting.

## Step 0 — Command map (50 subcommands; nothing else exists)
Run `--help` on any of these rather than guessing flags.

| Group | Commands |
|:--|:--|
| State / ops | `status`, `next-action`, `handoff`, `solve-task`, `metrics`, `rescore`, `queue`, `daemon`, `daemon-stop` |
| Quota / ledger | `sync-quota`, `submit-ledger`, `mining-brief` |
| Fields | `sync-fields`, `probe-fields`, `select-library` |
| Sealed waves | `prepare-hypothesis`, `ingest-hypothesis`, `compile-spec`, `prepare-seeds`, `ingest-seeds`, `compile-seeds`, `run-wave`, `enhance` |
| Evolution | `prepare-evolve`, `ingest-evolve`, `evolve-payout`, `prepare-optimize`, `ingest-optimize` |
| Audit / distill | `prepare-audit`, `ingest-audit`, `prepare-distill`, `ingest-distill` |
| Ranking / payout | `rank-payout`, `portfolio-health`, `osmosis-plan`, `replace-radar`, `settings-sweep`, `compress-expr` |
| ProdCorr / submit | `prodcorr-daemon`, `promote-quick`, `verify-active`, `submit-alpha` |
| Knowledge base | `kb-sync`, `kb-query`, `kb-auto-clean`, `kb-prepare-clean`, `kb-ingest-clean`, `kb-history`, `kb-rollback`, `radar` |

Common flags accepted by every subcommand: `--config`, `--db-path`, `--tasks-dir`, `--reports-dir`, `--kb-dir`, `--dry-run`, `--replay`.

## Step 1 — Poll State Conductor (0 sim)
```powershell
& "d:\Brian 打工人\.venv\Scripts\python.exe" -m wqb_harness.pipelines.harness_cli next-action --region DEU --delay 1 --json
& "d:\Brian 打工人\.venv\Scripts\python.exe" -m wqb_harness.pipelines.harness_cli handoff --region DEU --delay 1
```
If `stage == "WAITING_FOR_AI"`, solve pending `workspace/tasks/*_task_*.json` first (write schema-valid JSON to `expected_result_path` or run `solve-task --task <path> --ingest`).

## Step 2 — Sync & Probe Fields (when `SYNC_FIELDS`)
```powershell
& "d:\Brian 打工人\.venv\Scripts\python.exe" -m wqb_harness.pipelines.harness_cli sync-fields --targets DEU/1/TOP500 --datasets <DATASET>
& "d:\Brian 打工人\.venv\Scripts\python.exe" -m wqb_harness.pipelines.harness_cli probe-fields --region DEU --delay 1 --universe TOP500 --dataset <DATASET>
```

## Step 3 — Cognitive Station 1: Hypothesis / Seeds -> Sealed QUICK Wave
```powershell
& "d:\Brian 打工人\.venv\Scripts\python.exe" -m wqb_harness.pipelines.harness_cli prepare-hypothesis --region DEU --delay 1 --universe TOP500 --dataset <DATASET>
# Solve hyp_task_*.json -> ingest-hypothesis (or solve-task --ingest --out-wave wave_quick.json)
& "d:\Brian 打工人\.venv\Scripts\python.exe" -m wqb_harness.pipelines.harness_cli run-wave --wave wave_quick.json
```
Or `prepare-seeds` -> `ingest-seeds` -> `compile-seeds` -> `run-wave`.

## Step 4 — Stepwise Settings Sweep & Compression (Lesson 61 Guarded)
```powershell
& "d:\Brian 打工人\.venv\Scripts\python.exe" -m wqb_harness.pipelines.harness_cli settings-sweep --region DEU --delay 1 --dataset <DATASET> --axis universe --state-file sweep_state.json --out sweep_univ.json
& "d:\Brian 打工人\.venv\Scripts\python.exe" -m wqb_harness.pipelines.harness_cli compress-expr --delay 1 --expr "<EXPR>"
```
> **Lesson 61 (PPA force-route trap)**: a D1 alpha with `unique_ops <= 8` AND `non_group_fields <= 3` is routed to Power Pool by the platform no matter which channel you request, and returns **HTTP 403** once the daily PPA quota is spent. So `PURE_ATOM` / `PYRAMID_RA` need `unique_ops > 8` or `non_group_fields > 3`; `PPA` needs `delay=1, unique_ops <= 8, non_group_fields <= 3`.
> **Counting**: these are UNIQUE operator counts, not call counts. `ts_backfill` / `group_backfill` are exempt; `market/sector/industry/subindustry/country/exchange` are exempt from the field cap. The platform's own `operatorCount` field is the *call* count (incl. exempt ops) — do not use it as the unique-op figure.

## Step 5 — Cognitive Station 2: Attribution-First KB + ProdCorr Evolution -> DeltaGate
```powershell
& "d:\Brian 打工人\.venv\Scripts\python.exe" -m wqb_harness.pipelines.harness_cli prepare-evolve --region DEU --delay 1
# Inspect failure_attribution -> solve evolve_task_*.json (3 convergent citing prescription_id + 1 exploration, 1 round/parent cap, Stage-A structural guard) -> ingest-evolve --out wave_evolve.json
& "d:\Brian 打工人\.venv\Scripts\python.exe" -m wqb_harness.pipelines.harness_cli run-wave --wave wave_evolve.json
```

## Step 6 — Promote FULL (`PROMISING`) & Cognitive Station 3 (`FinalAuditor` -> `PENDING_REVIEW`)
```powershell
& "d:\Brian 打工人\.venv\Scripts\python.exe" -m wqb_harness.pipelines.harness_cli promote-quick --region DEU --delay -1 --carry-path workspace/waves/promote_carry.json --out wave_full.json
& "d:\Brian 打工人\.venv\Scripts\python.exe" -m wqb_harness.pipelines.harness_cli run-wave --wave wave_full.json
& "d:\Brian 打工人\.venv\Scripts\python.exe" -m wqb_harness.pipelines.harness_cli prepare-audit --region DEU --dataset <DATASET>
# Solve audit_task_*.json (two-sided debate + 3-part platform_description) -> ingest-audit
```
> `--delay -1` means **no delay filter at all** (promotes every delay in the region: D0, D1, D2, …), not merely "including D0". Omit `--delay` or pass a concrete value to restrict to one delay. Also supports RA check-aware translation, soft-setting coalescing, and `--carry-path` leftovers; consumed QUICK sources transition to `QUICK_PROMOTED`.

## Step 7 — Cognitive Station 4 (`DeltaDistiller`), Rank & Authorized Submit
```powershell
# Mandatory whenever next-action / handoff shows undistilled_breakthroughs_count > 0:
& "d:\Brian 打工人\.venv\Scripts\python.exe" -m wqb_harness.pipelines.harness_cli prepare-distill --region DEU
# Solve distill_task_*.json -> ingest-distill
& "d:\Brian 打工人\.venv\Scripts\python.exe" -m wqb_harness.pipelines.harness_cli rank-payout --region DEU --require-audited --top-n 8
& "d:\Brian 打工人\.venv\Scripts\python.exe" -m wqb_harness.pipelines.harness_cli submit-alpha --alpha-ids <ID> --description "Idea: ...; Rationale for data used: ...; Rationale for operators used: ..." --i-authorize-submit
& "d:\Brian 打工人\.venv\Scripts\python.exe" -m wqb_harness.pipelines.harness_cli handoff --region DEU --delay 1 --write HANDOFF.md
```
Never submit without explicit user authorization (`--i-authorize-submit`).

## Step 8 — Ops Toolkit (quota / ledger / payout / replacement)
All read-only unless noted; none of these can submit.

```powershell
# Quota: reconcile the local simulation ledger with the platform activity buckets
& "d:\Brian 打工人\.venv\Scripts\python.exe" -m wqb_harness.pipelines.harness_cli sync-quota [--lookback-days 3]

# A1: today's submission slots — ACCOUNT-WIDE 4 Regular + 1 Super per US-Eastern day
& "d:\Brian 打工人\.venv\Scripts\python.exe" -m wqb_harness.pipelines.harness_cli submit-ledger [--region DEU] [--json]

# A6: allocate the 100,000 Osmosis points across live alphas
& "d:\Brian 打工人\.venv\Scripts\python.exe" -m wqb_harness.pipelines.harness_cli osmosis-plan --region USA [--total 100000] [--write-report osmosis.md]

# B: re-check live alphas for ProdCorr drift AND N-period VF decline
& "d:\Brian 打工人\.venv\Scripts\python.exe" -m wqb_harness.pipelines.harness_cli replace-radar --region USA [--write-back] [--json]

# Payout ranking + orthogonal portfolio (MWIS on abs(corr))
& "d:\Brian 打工人\.venv\Scripts\python.exe" -m wqb_harness.pipelines.harness_cli rank-payout --region DEU --require-audited --top-n 8
& "d:\Brian 打工人\.venv\Scripts\python.exe" -m wqb_harness.pipelines.harness_cli portfolio-health --region DEU
```
> `rank-payout` / `portfolio-health` omit `--max-pair-corr` by default so `family_strategy.self_corr_hard_max` in `settings.yaml` governs; pass it only to override.

## Step 9 — Submission switches (all fail-closed by default)
| Flag | Effect |
|:--|:--|
| `--i-authorize-submit` | Required for any live POST. Without it the CLI refuses (exit 2). |
| `--authorize-extra-slot` | Overrides the 5th+ regular submission of a platform day; logs a warning. |
| `--bypass-genius-gate` | Skips the Genius Net-Impact veto (use only when margin evidence genuinely cannot be obtained). |
| `--skip-pc-check` | Skips the local ProdCorr gate — **NOT recommended**: freshness (TTL ≤ 24h) and `pc_hard_max` are the A2 safeguards. |
| `--dry-run` | Runs the full preflight and prints the plan; no platform POST. |
