---
name: wqb-repair
description: Symptom-driven single-variable repair for WQB alphas. Activate when a simulation fails a check and needs a prescription_id-based surgery. References dead-paths to avoid repeated failures.
---

# Repair — 症状诊断与单变量手术

## 触发条件
- 回测有失败检查项，需按药方做结构手术。

## 输入契约
- 症状码取自 `uv run wqb gate screen --input sim.json --channel RA|ATOM|PPA --campaign campaigns/<id>` 与 `uv run wqb gate end-gate --input sim.json --campaign campaigns/<id>` 的失败 check 名称；`prescription_id` 对应 `.agents/skills/wqb-repair/references/dead-paths.md` 的历史处方。
- 注意：cli.py 中不存在独立的 diagnose / validate-opt 子命令，旧引用已移除，不得再写不存在命令。

## 核心规则
- 一次只改一个轴（结构/字段/中性化）；改完用 `precheck --mode repair` + `sim` + `gate` 复核，单轴改动人工核对 diff，多轴即撤销。
- 禁盲调 decay / 窗口 ±10% 雕花（见 dead-paths）；`--mode repair` 近门打磨 ≤3 轮、差距 ≤10%（settings.yaml `precheck_repair_max_rounds|precheck_repair_max_gap_pct`）。
- 降换手优先 `settings.decay`；降 PC 靠改持仓构成（`trade_when`/`ts_delta`/换中性化）。

## 核心命令（均为 cli.py 实存命令）
```bash
# 1) 取症状：失败 check 名称（screen / end-gate 的 verdict + evidence_rows）
uv run wqb gate screen --input sim.json --channel RA --campaign campaigns/<id>
uv run wqb gate end-gate --input sim.json --channel RA --campaign campaigns/<id>
# 2) 修复批预检（mode=repair），拿到一次性令牌
uv run wqb precheck --draft repaired.json --channel RA --mode repair --campaign campaigns/<id>
# 3) 复测（live 必须带 --precheck-token）
uv run wqb sim --campaign campaigns/<id> --draft repaired.json --channel RA --mode repair --precheck-token <nonce> --live
# 4) 过门复核：自相关 / 零额度 PC 前置 / ProdCorr / 稳健三件套
uv run wqb gate selfcorr --input sim.json --os-pnls pnls.json --channel RA --campaign campaigns/<id>
uv run wqb gate pc-preflight --input sim.json --os-pnls pnls.json --prod-corr-reference curves.json --channel RA --campaign campaigns/<id>
uv run wqb gate prodcorr --input sim.json --prod-corr 0.55 --channel RA --campaign campaigns/<id>
uv run wqb robust --alpha-id <ID> --expr "<expr>" --campaign campaigns/<id> --original-sharpe <S> --variant-sharpes variants.json
```

## 退出条件
单轴改动 + precheck exit 0 + gate 非 FAIL + robust verdict=PASS；否则撤销本轮。

## REJECT
- 纯数值微调 / 命中死路 / 多轴同时改动 / 缺证据仍 PASS。
