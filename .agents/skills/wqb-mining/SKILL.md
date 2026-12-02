---
name: wqb-mining
description: Zero-exploration runbook for WorldQuant BRAIN alpha mining (挖因子 / 挖矿) in this workspace. Activate immediately when the user asks to mine alphas, select datasets, design bare signals, run stepwise settings sweeps, compress operators, check portfolio rho_bar / ProdCorr, or rank payout candidates — without reading repo source code.
---

# WQB Alpha Mining Runbook (Embedded-AI Harness v3)

Use `"d:\Brian 打工人\.venv\Scripts\python.exe"` with `-m wqb_harness.pipelines.harness_cli`.
**Rule 0 (No Free-Floating AI)**: NEVER hand-craft unsealed `wave.json` or raw `spec.json` outside `workspace/tasks/`. Let Python drive via `next-action` and sealed `TaskEnvelope`s.

## Step 1 — Poll State Conductor (0 sim)
```powershell
& "d:\Brian 打工人\.venv\Scripts\python.exe" -m wqb_harness.pipelines.harness_cli next-action --region DEU --delay 1 --json
& "d:\Brian 打工人\.venv\Scripts\python.exe" -m wqb_harness.pipelines.harness_cli handoff --region DEU --delay 1
```
If `stage == "WAITING_FOR_AI"`, solve pending `workspace/tasks/*_task_*.json` first (write schema-valid JSON to `expected_result_path` or run `solve-task --task <path> --ingest`).

## Step 2 — Sync & Probe Fields (when `SYNC_FIELDS`)
```powershell
& "d:\Brian 打工人\.venv\Scripts\python.exe" -m wqb_harness.pipelines.harness_cli sync-fields --targets DEU/1/TOP500 --datasets <DATASET>
& "d:\Brian 打工人\.venv\Scripts\python.exe" -m wqb_harness.pipelines.harness_cli probe-fields --region DEU --delay 1 --dataset <DATASET>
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
> **Lesson 61**: D1 `PURE_ATOM` / `PYRAMID_RA` requires `ops > 8 or fields > 3`; `PPA` requires `delay=1, ppa_calls <= 8, fields <= 3`.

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
> Supports `--delay -1` (all delays, including D0), RA check-aware translation, soft-setting coalescing, and `--carry-path` leftovers; consumed QUICK sources transition to `QUICK_PROMOTED`.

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
