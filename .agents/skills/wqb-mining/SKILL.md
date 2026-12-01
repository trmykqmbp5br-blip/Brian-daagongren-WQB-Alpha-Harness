---
name: wqb-mining
description: >-
  Zero-exploration runbook for WorldQuant BRAIN alpha mining (挖因子 / 挖矿) in this workspace.
  Activate immediately when the user asks to mine alphas, select datasets, design bare signals,
  run stepwise settings sweeps, compress operators, check portfolio rho_bar / ProdCorr, or rank
  payout candidates — without reading repo source code.
---

# WQB Alpha Mining — Unified Research Runbook (ZX39697 + GM/AEGIS/AlphaForge)

## Rule #0: Single-Command Context & Objective Discipline
- Do **NOT** explore `wqb_harness/` source code or write ad-hoc fetch scripts.
- Start with one read-only brief (quota, DB pool, cached datasets, guardrails) and dataset library ranking:
  ```powershell
  & "d:\Brian 打工人\.venv\Scripts\python.exe" -m wqb_harness.pipelines.harness_cli mining-brief --region DEU
  & "d:\Brian 打工人\.venv\Scripts\python.exe" -m wqb_harness.pipelines.harness_cli select-library --region DEU --delay 1
  ```
- Inspect fields of a cached dataset locally (0 network):
  ```powershell
  & "d:\Brian 打工人\.venv\Scripts\python.exe" -m wqb_harness.pipelines.harness_cli mining-brief --region DEU --delay 1 --dataset <dataset_id>
  ```
- Sync missing `(region, delay, universe)` metadata cleanly (0 sim quota):
  ```powershell
  & "d:\Brian 打工人\.venv\Scripts\python.exe" -m wqb_harness.pipelines.harness_cli sync-fields --targets DEU/1/TOP500,DEU/0/TOP500
  ```

## Core Principles (ZX39697 + GM/AEGIS/AlphaForge)
1. **Optimize Portfolio OOS Sharpe AC ($\bar{S}_{\text{OS}} / \sqrt{1/N + (N-1)/N \cdot \bar{\rho}}$)**:
   - Low pairwise correlation (`<= 0.50`, target intra-region $\bar{\rho} \approx 0.05$) beats high single-alpha Sharpe with high overlap.
   - Check `portfolio-health` / `rank-payout` (`ρ̄`, `Combined Sharpe`, `S_A * S_P * S_H`, `Investability`).
2. **Pure Single-Dataset ATOM First (No Blind Signal Mixing)**:
   - `atom_single_dataset_lock=true` is enforced by `compile-spec` and `evolve-payout` by default.
   - Never combine weak signals across datasets (`rank(a)+rank(b)`) to clear 1.58 unless explicitly authorized (`allow_cross_dataset: true`).
3. **Hard Guardrails & PPA Auto-Routing Trap**:
   - `<= 20` total operators, `<= 12` distinct operators, `group_backfill <= 2`, `len <= 400`, no stacked weapons, no bare `VECTOR` (`vec_avg(...)`), Exact-4 batches, 90-day submitted field ban.
   - **PPA Route Warning**: Delay-1 EQUITY alphas with `distinct_ops <= 8` and `fields <= 3` auto-route to PPA on the platform (and hit 403 if PPA quota is full).
   - Always run `compress-expr` (ZX39697 lossless OP compression) before final submission review to trim redundant wrappers without changing PnL.
4. **Safety Redlines**:
   - Default audit outcome is `PENDING_REVIEW` (never auto-submit or auto-blue).
   - Ask user authorization before live quota-consuming runs (`run-wave --sim-mode FULL`, `prodcorr-daemon`).
   - Only run `submit-alpha --alpha-ids <ID> --i-authorize-submit` after explicit user authorization.

## 6-Step Unified Mining Pipeline (QUICK Screen -> Controlled Sweep -> FULL Verify)
1. **Library & Brief (0 quota)**:
   - `harness_cli mining-brief --region DEU`
   - `harness_cli select-library --region DEU --delay 1`
2. **Stage 1 Bare Signal Spec -> QUICK Screen** (simple, 1–2 fields, clean economic question):
   - `harness_cli compile-spec --spec <spec.json> --out <wave.json> --sim-mode QUICK`
   - `harness_cli run-wave --wave <wave.json> --slots 4 --sim-mode QUICK`
3. **Stage 1 PnL Dedup (`|corr| <= 0.50`) + Controlled Stepwise Settings Sweep** (1 axis at a time: `universe -> neutralization -> decay`):
   - `harness_cli settings-sweep --region DEU --dataset <ds> --axis universe --out <sweep_u.json> --sim-mode QUICK`
   - `harness_cli settings-sweep --region DEU --dataset <ds> --axis neutralization --out <sweep_n.json> --sim-mode QUICK`
   - `harness_cli settings-sweep --region DEU --dataset <ds> --axis decay --out <sweep_d.json> --sim-mode QUICK`
4. **Symptom Evolution & OP Compression**:
   - `harness_cli evolve-payout --region DEU --out <wave_next.json> --max-batches 40 --sim-mode QUICK`
   - `harness_cli compress-expr --expr "<expr>" --delay 1`
5. **Promote & FULL Verification**:
   - `harness_cli promote-quick --region DEU --out <wave_full.json> [--allow-ppa]`
   - `harness_cli run-wave --wave <wave_full.json> --slots 4 --sim-mode FULL --max-sims 16`
   - `harness_cli prodcorr-daemon --region DEU --max-checks 40`
6. **Portfolio Health & Payout Ranking (`ρ̄`, Combined Sharpe, VF Diversity)**:
   - `harness_cli rank-payout --region DEU --max-pair-corr 0.50 --top-n 8`
   - `harness_cli portfolio-health --region DEU`
