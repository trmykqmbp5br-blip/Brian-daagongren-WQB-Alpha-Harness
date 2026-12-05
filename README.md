# WQB Alpha Harness

> **单一权威源**：仓库根 [AGENTS.md](AGENTS.md)（全局宪法） + `uv run wqb <subcommand>`（唯一 CLI）。
> 本 README 只做导航与快速上手；规则口径、数值阈值一律不在本文维护。
> 旧架构（`job_queue` / `portfolio_score` 单一准入门槛 / Station 1→4 过渡链路）已废弃。

## 现行架构

**宪法 + 9 Skills + wqb CLI + Web 人工确认台**

- **宪法**：根 `AGENTS.md` ≤18KB，定义 5 条不变量、9 个正交 Skill 路由、不可跳闸门与四层保存边界。
- **9 个 Skill**：`.agents/skills/<name>/SKILL.md`（各 ≤100 行），按工序链
  orchestrator → research → generator → precheck → sim → repair/robustness → skeptic-gate → migrate/session-close。
- **唯一 CLI**：`uv run wqb <subcommand>`（`wqb_harness/cli.py`）。10 个子命令：
  `precheck` / `sim` / `digest` / `gate` / `robust` / `kb` / `state` / `migrate` / `daemon` / `review`。
- **Web 人工确认台**：`wqb review` 生成五维健康卡；提交按钮仅在
  `skeptic_verdict == PASS` 且人工点击后由 `alpha_submitter` 执行并回读确权。**永不自动提交 Alpha**。

## 快速开始（Windows / Python 3.12 / uv）

```powershell
uv sync --dev
uv run wqb --help
uv run wqb state check-constitution
uv run pytest
# 人工确认台（Web，默认 127.0.0.1:8765）：双击 start_web.bat 或命令行启动
uv run python -m wqb_harness.web.server
```

## 关键流程

- **回测**：`ast_sandbox` 预检 → `sim_runner` 注入式 adapter（默认 DryRun，0 API/0 额度）→
  `ledger_digest` 单行账本 + `CURRENT.json` SHA256。原始 JSON 只落 `campaigns/<id>/batches/`。
- **质量漏斗**：`wqb gate screen/prune/end-gate/selfcorr/prodcorr`（通道专属 Failed 判定）→
  `wqb robust` 三件套 → `wqb-skeptic-gate` 独立对抗裁决。任一 `UNKNOWN` 即停。
- **通道**：RA / ATOM / PPA 分流，核心指标速查表见 [AGENTS.md §4.2](AGENTS.md)。
  单字段 Pure ATOM 双标可加 `--allow-ppa-dual` 免于为躲强制分流硬堆算子。
- **知识底座**：`kb_store` SQLite FTS5（零 PyTorch），`wqb kb search --top 7 --explore 3`。
- **守护进程**：`start_daemon.bat` → `uv run wqb daemon --dry-run`（3+1 槽位 dry-run 规划器，从不提交）。
  熔断 `.state/STOP`（退出）/ 暂停 `.state/PAUSE`（跳过本轮），均在仓库根。

## 文档导航

- 宪法与规则：[AGENTS.md](AGENTS.md)
- 文档索引：[docs/README.md](docs/README.md)
- 平台细则：[wqb_harness/kb/rules/](wqb_harness/kb/rules/)
- 定版结论纪律：[knowledge/canonical/POLICY.md](knowledge/canonical/POLICY.md)
- 有效骨架：[knowledge/templates/verified_skeletons.md](knowledge/templates/verified_skeletons.md)
- 平台机制死路：[.agents/skills/wqb-repair/references/dead-paths.md](.agents/skills/wqb-repair/references/dead-paths.md)
- 旧材料归档：[docs/archive/](docs/archive/)（只读，勿照做）

## 运行期产物（不入库）

`.state/`、`campaigns/*/batches/`、`pnl_store/` 由 `.gitignore` 排除；`campaigns/.gitkeep` 保证目录存在。
凭据只从环境变量 `WQB_EMAIL` / `WQB_PASSWORD` 或用户本地配置读取，绝不写入仓库。

## 放开 live 前待办（已登记，不影响当前验收）

1. 跨区迁移补 `allowed_universes` / 默认宇宙表（EUR TOP2500、ASI MINVOL1M）。
2. `wqb_harness/core/ast_corrector.py` 按 `wqb_harness/data/operators_registry.json` 动态 fallback
   （`ts_decay_exp_window` 不在白名单时降级 `ts_decay_linear`）。
