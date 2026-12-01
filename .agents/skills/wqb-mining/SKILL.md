---
name: wqb-mining
description: Zero-exploration runbook for WorldQuant BRAIN alpha mining (挖因子 / 挖矿) in this workspace. Activate immediately when the user asks to mine alphas, select datasets, design bare signals, run stepwise settings sweeps, compress operators, check portfolio rho_bar / ProdCorr, or rank payout candidates — without reading repo source code.
---

# WQB Alpha Mining Runbook (Single-Trunk v2)

Use the workspace venv Python (`"d:\Brian 打工人\.venv\Scripts\python.exe"`) with `-m wqb_harness.pipelines.harness_cli`.
Do **NOT** explore repo source code before running these commands.

## Step 1 — Session Handoff & Library Selection (0 sim)
```powershell
& "d:\Brian 打工人\.venv\Scripts\python.exe" -m wqb_harness.pipelines.harness_cli handoff --region DEU --delay 1
& "d:\Brian 打工人\.venv\Scripts\python.exe" -m wqb_harness.pipelines.harness_cli mining-brief --region DEU --delay 1
& "d:\Brian 打工人\.venv\Scripts\python.exe" -m wqb_harness.pipelines.harness_cli select-library --region DEU --delay 1 --top-n 15
```
Check `S_A` (`ATOM_RECOVERY_PRIORITY` if `< 0.50`), `atom_escape_datasets`, and `crowded_families`.

## Step 2 — Probe Fields (0 sim)
```powershell
& "d:\Brian 打工人\.venv\Scripts\python.exe" -m wqb_harness.pipelines.harness_cli probe-fields --region DEU --delay 1 --dataset <DATASET>
```
Populates `field_probe_profiles` (`[FREQ:*]`) for adaptive backfill (`5`/`63`/`120`) and completeness snapshots.

## Step 3 — Compile & Explore (QUICK, default cap 80)
Option A (from `seed_signals` DB):
```powershell
& "d:\Brian 打工人\.venv\Scripts\python.exe" -m wqb_harness.pipelines.harness_cli compile-seeds --region DEU --delay 1 --universe TOP500 --dataset <DATASET> --sim-mode QUICK --out wave_quick.json
```
Option B (from hypothesis spec JSON):
```powershell
& "d:\Brian 打工人\.venv\Scripts\python.exe" -m wqb_harness.pipelines.harness_cli compile-spec --spec spec.json --out wave_quick.json --sim-mode QUICK
```
Execute Exact-4 wave (writes `QUICK_SIMULATED` / `QUICK_CANDIDATE`):
```powershell
& "d:\Brian 打工人\.venv\Scripts\python.exe" -m wqb_harness.pipelines.harness_cli run-wave --wave wave_quick.json
```

## Step 4 — Stepwise Settings Sweep (0 -> 1 -> 2 lock-forward)
Lock best prior settings across `universe -> neutralization -> decay` via `--state-file`:
```powershell
& "d:\Brian 打工人\.venv\Scripts\python.exe" -m wqb_harness.pipelines.harness_cli settings-sweep --region DEU --delay 1 --dataset <DATASET> --axis universe --state-file sweep_state.json --out sweep_univ.json
& "d:\Brian 打工人\.venv\Scripts\python.exe" -m wqb_harness.pipelines.harness_cli settings-sweep --region DEU --delay 1 --dataset <DATASET> --axis neutralization --state-file sweep_state.json --out sweep_neut.json
& "d:\Brian 打工人\.venv\Scripts\python.exe" -m wqb_harness.pipelines.harness_cli settings-sweep --region DEU --delay 1 --dataset <DATASET> --axis decay --state-file sweep_state.json --out sweep_decay.json
```

## Step 5 — Optimize, Evolve & Compress (Lesson 61 Guarded)
- **Symptom optimize / Rule evolve**: `prepare-optimize` / `ingest-optimize` or `evolve-payout` (auto-triggers 2-batch ATOM -> dual-dataset `PYRAMID_RA` escape when stuck).
- **Lossless OP compression**:
```powershell
& "d:\Brian 打工人\.venv\Scripts\python.exe" -m wqb_harness.pipelines.harness_cli compress-expr --delay 1 --expr "<EXPR>"
```
> **Lesson 61 Warning**: D1 `PURE_ATOM` / `PYRAMID_RA` alphas require `ops > 8 or fields > 3`; `PPA` requires `delay=1, ppa_calls <= 8, fields <= 3`. Do NOT over-compress D1 non-PPA alphas below the Lesson 61 floor.

## Step 6 — Promote QUICK -> FULL (`PROMISING`) & Audit (`PENDING_REVIEW`)
```powershell
& "d:\Brian 打工人\.venv\Scripts\python.exe" -m wqb_harness.pipelines.harness_cli promote-quick --region DEU --delay 1 --out wave_full.json
& "d:\Brian 打工人\.venv\Scripts\python.exe" -m wqb_harness.pipelines.harness_cli run-wave --wave wave_full.json
& "d:\Brian 打工人\.venv\Scripts\python.exe" -m wqb_harness.pipelines.harness_cli prepare-audit --region DEU --dataset <DATASET>
& "d:\Brian 打工人\.venv\Scripts\python.exe" -m wqb_harness.pipelines.harness_cli ingest-audit --region DEU --dataset <DATASET>
```

## Step 7 — Rank Audited Candidates, Submit & Distill
```powershell
& "d:\Brian 打工人\.venv\Scripts\python.exe" -m wqb_harness.pipelines.harness_cli rank-payout --region DEU --require-audited --top-n 8
& "d:\Brian 打工人\.venv\Scripts\python.exe" -m wqb_harness.pipelines.harness_cli portfolio-health --region DEU
& "d:\Brian 打工人\.venv\Scripts\python.exe" -m wqb_harness.pipelines.harness_cli submit-alpha --alpha-ids <ID> --description "Idea: ...; Rationale for data used: ...; Rationale for operators used: ..." --i-authorize-submit
& "d:\Brian 打工人\.venv\Scripts\python.exe" -m wqb_harness.pipelines.harness_cli handoff --region DEU --delay 1 --write HANDOFF.md
```
Never submit without explicit user authorization (`--i-authorize-submit`).
