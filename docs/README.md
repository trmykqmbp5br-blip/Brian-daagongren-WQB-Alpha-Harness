# WQB Alpha Harness — 文档索引

> 权威规则在仓库根 [AGENTS.md](../AGENTS.md) 与 [README.md](../README.md)；本文只做导航。
> 旧架构（`job_queue` / `portfolio_score` 单一价值标尺 / Station 1→4 过渡链路）已废弃，
> 勿按旧交接文档施工。

## 当前架构（宪法 + 9 Skills + wqb CLI + Web 人工确认台）

- 控制平面：根 `AGENTS.md` + 9 个正交 Skill（`.agents/skills/`）。
- 唯一 CLI：`uv run wqb <subcommand>`（10 个子命令，详见根 README）。
- 回测/账本：`ast_sandbox` → `sim_runner` → `ledger_digest` + `CURRENT.json` SHA256。
- 质量出口：`quality_gate` → `robustness_audit` → `skeptic_gate` → Web 人工确认台（`wqb review`）。
- 知识底座：SQLite FTS5（零 PyTorch），`wqb kb search/read`。

## 结论性知识

- [定版结论收录纪律](../knowledge/canonical/POLICY.md)
- [已验证表达式骨架](../knowledge/templates/verified_skeletons.md)
- [平台机制死路](../.agents/skills/wqb-repair/references/dead-paths.md)
- 平台细则：[`kb/rules/`](../wqb_harness/kb/rules/)（赛道 / 卫生法 / 探针纪律 / GLB）

> 历史战役跑出的经验结论已按新纪律清除，理由见 POLICY.md 的「清理记录」。

## 历史归档（只读，勿照做）

- [`archive/`](archive/)：旧交接材料与旧实施计划副本，仅作考古。
  - `archive/实验交接文档.md`、`archive/流程改造实施交接文档.md`、`archive/wqb-mining_SKILL.md`

## 放开 live 前待办

1. 跨区迁移补 `allowed_universes` / 默认宇宙表（EUR TOP2500、ASI MINVOL1M）。
2. `wqb_harness/core/ast_corrector.py` 按 `wqb_harness/data/operators_registry.json` 动态 fallback
   （`ts_decay_exp_window` 缺失时降级 `ts_decay_linear`）。
