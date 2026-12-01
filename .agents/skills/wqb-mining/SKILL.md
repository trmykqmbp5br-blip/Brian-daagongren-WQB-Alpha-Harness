---
name: wqb-mining
description: >-
  Zero-exploration runbook for WorldQuant BRAIN alpha mining (挖因子 / 挖矿) in this workspace.
  Activate immediately when the user asks to mine alphas, design factor specs, run waves,
  evolve alphas, check ProdCorr, or rank payout candidates — without reading repo source code.
---

# WQB Alpha Mining — Zero-Exploration Runbook

## Rule #0: Do NOT Explore the Repo or Fetch Fields via Ad-Hoc AI Scripts
- Do **NOT** list project directories, read `wqb_harness/` Python files, read old handover docs, or write ad-hoc scripts to fetch `/data-fields` in parallel.
- Start every mining session with **one read-only command** to get live quota, DB pool, cached datasets, and guardrails:
  ```powershell
  & "d:\Brian 打工人\.venv\Scripts\python.exe" -m wqb_harness.pipelines.harness_cli mining-brief --region DEU
  ```
- To inspect fields of a cached dataset locally (0 network):
  ```powershell
  & "d:\Brian 打工人\.venv\Scripts\python.exe" -m wqb_harness.pipelines.harness_cli mining-brief --region DEU --delay 1 --dataset <dataset_id>
  ```
- If a `(region, delay)` is missing from local `datafields_cache` (0 sim quota, pure Python):
  ```powershell
  & "d:\Brian 打工人\.venv\Scripts\python.exe" -m wqb_harness.pipelines.harness_cli sync-fields --targets DEU/0/TOP500,DEU/1/TOP500
  ```

## Hard Guardrails (Never Violate)
1. **Operator ceilings**: Total operators `<= 20` per expression (`count_total_operators`), distinct operators `<= 12`.
2. **Complexity & speed**: `group_backfill <= 2` (prefer `ts_backfill(x, 63)`), `len(expr) <= 400`, no stacked weapons (`winsorize(quantile(...))` is rejected), no bare `VECTOR` fields (must wrap `vec_avg(...)`).
3. **Exact-4 & 90-day ban**: Every simulation batch must have exactly 4 expressions sharing one `SimSettings`; 90-day submitted fields are hard-blocked.
4. **Safety redlines**: Default status is `PENDING_REVIEW` (never auto-submit or auto-blue). Ask the user before running live quota-spending commands (`run-wave --sim-mode FULL`, `prodcorr-daemon`). **Only when the user explicitly authorizes submitting specific alpha ID(s)**, run `harness_cli submit-alpha --alpha-ids <ID> --i-authorize-submit` (after verifying `--dry-run` preflight passes `<=20` ops, FULL mode, and `PC < 0.70`).

## Lightweight Hypothesis Spec Template (<= 30 lines)
Write a spec JSON (e.g. `spec.json`) and let `compile-spec` validate fields, 90-day bans, `VECTOR` wrapping, operator limits, and Exact-4 packing:
```json
{
  "spec_name": "deu_example_v1",
  "region": "DEU",
  "universe": "TOP500",
  "delay": 1,
  "dataset_id": "model36",
  "economic_thesis": "Short 1-sentence economic rationale",
  "pillars": {
    "p1": ["field_a", "field_b"],
    "p2": ["field_c"]
  },
  "crowding_field": "global_institutional_preference_rank",
  "templates": ["standalone_rank", "pair_sum_gaussian", "custom:my_struct"],
  "custom_templates": {
    "my_struct": {
      "template": "quantile(ts_delta({field}, 22), driver='gaussian')",
      "fields": ["field_a", "field_b"]
    }
  },
  "grid": { "decay": [3, 6], "neutralization": ["INDUSTRY", "FAST"], "truncation": [0.03] }
}
```
Placeholders in `custom_templates`: `{field}` (iterates `fields`), `{field:exact_id}`, `{crowd}`.

## Simulation Modes (User-Selectable: QUICK vs FULL)
- **`QUICK` (default for screening)**: Unlimited daily quota, ~2x throughput, `visualization=false`. Stores results as `QUICK_CANDIDATE` / `QUICK_SIMULATED` (never `PENDING_REVIEW`, never consumes ProdCorr).
- **`FULL` (for submission verification)**: Consumes `QuotaGuard` daily budget, runs Theme/Competition/Cluster checks, upgrades `QUICK_*` rows in-place to `PENDING_REVIEW`.
- Switch modes anytime via `--sim-mode QUICK` or `--sim-mode FULL` as instructed by the user.

## 6-Step Mining Workflow (Quick Screening -> Full Verification)
1. **Brief**: `& "d:\Brian 打工人\.venv\Scripts\python.exe" -m wqb_harness.pipelines.harness_cli mining-brief --region DEU`
2. **Compile (QUICK default)**: `& "d:\Brian 打工人\.venv\Scripts\python.exe" -m wqb_harness.pipelines.harness_cli compile-spec --spec <spec.json> --out <wave.json> [--sim-mode QUICK|FULL]`
3. **Simulate QUICK (unlimited quota, ask user before live)**: `& "d:\Brian 打工人\.venv\Scripts\python.exe" -m wqb_harness.pipelines.harness_cli run-wave --wave <wave.json> --slots 4 --sim-mode QUICK`
4. **Promote & Verify FULL (0-quota local SelfCorr dedup -> FULL)**:
   - `& "d:\Brian 打工人\.venv\Scripts\python.exe" -m wqb_harness.pipelines.harness_cli promote-quick --region DEU --out <wave_full.json> [--allow-ppa]`
   - `& "d:\Brian 打工人\.venv\Scripts\python.exe" -m wqb_harness.pipelines.harness_cli run-wave --wave <wave_full.json> --slots 4 --sim-mode FULL --max-sims 16`
5. **Evolve / ProdCorr**:
   - `& "d:\Brian 打工人\.venv\Scripts\python.exe" -m wqb_harness.pipelines.harness_cli evolve-payout --region DEU --out <wave_next.json> --max-batches 40 [--sim-mode QUICK|FULL]`
   - `& "d:\Brian 打工人\.venv\Scripts\python.exe" -m wqb_harness.pipelines.harness_cli prodcorr-daemon --region DEU --max-checks 40`
6. **Rank**: `& "d:\Brian 打工人\.venv\Scripts\python.exe" -m wqb_harness.pipelines.harness_cli rank-payout --region DEU --top-n 8`
