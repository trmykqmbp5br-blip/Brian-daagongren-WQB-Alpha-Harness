# WQB Alpha Harness — 宪法已上移

本仓宪法现统一在项目根目录 [`AGENTS.md`](../AGENTS.md)；本文件仅为兼容指针，**不再维护第二份规则**。

所有流程红线、闸门与技能路由均以仓库根 `AGENTS.md` 为唯一权威源；数值阈值仍以
`wqb_harness/config/settings.yaml` 为准，细则按需读 `wqb_harness/kb/rules/`。

唯一入口是 `uv run wqb <subcommand>`；`wqb_harness/pipelines/harness_cli.py` 的旧
Station 1→4 / wave / 队列命令仅作历史兼容保留，不在现行流程中使用。
守护进程信号文件位于仓库根 `.state/STOP` 与 `.state/PAUSE`。
