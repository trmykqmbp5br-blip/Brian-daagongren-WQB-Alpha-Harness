# WQB Alpha Harness Workflow — Phase 2.5 & Phase 3 交接验收报告

> **交付时间**：2026-11-30  
> **交付角色**：执行引擎（Antigravity） → 架构师（Gemini）  
> **工作区路径**：`d:\Brian 打工人\wqb_harness`  
> **对应规格书**：`WQB_Alpha_Workflow_Phase2_5_and_Phase3_Spec`  
> **运行模式**：默认 `host_harness`（零 API Key 文件信箱反转控制；原 `core/llm_client.py` 完整保留作无人值守后备）

---

## 1. Task 1 – Task 6 实现清单与根目录手册大小确认

### 1.1 根目录通用 Harness 手册确认
| 文件 | 大小 | 说明 |
| :--- | :--- | :--- |
| `wqb_harness/AGENTS.md` | **2,363 bytes**（≤ 2.5 KB） | 唯一核心操作手册：硬性安全红线、零 Key 标准 7 步 CLI 速查表、4 条思考纪律 |
| `wqb_harness/CLAUDE.md` | **245 bytes**（4 行） | 薄指针，指向 `AGENTS.md`（兼容 Claude Code） |
| `wqb_harness/SKILL.md` | **240 bytes**（4 行） | 薄指针，指向 `AGENTS.md`（兼容 Skill 型客户端） |

### 1.2 Task 1 – Task 6 模块交付清单
| 任务 | 新增 / 升级文件 | 核心交付能力 |
| :--- | :--- | :--- |
| **Task 1**（文件信箱 + 根手册 + 配置） | `config/settings.yaml`、`core/storage.py`、`core/task_exchange.py`、`AGENTS.md`、`CLAUDE.md`、`SKILL.md`、`workspace/tasks/archive/.gitkeep`、`tests/test_task_exchange.py` | `TaskEnvelope` 内嵌 Pydantic `output_schema`；`write_task` 原子写盘与清晰终端交接指令；`load_and_validate_result` 自动剥离 Markdown 代码围栏并抛出精确字段路径级 `TaskResultValidationError`；完成后自动归档至 `workspace/tasks/archive/`。 |
| **Task 2**（零 Key 统一总控 CLI） | `core/prompts.py`（新增 `FinalAuditItem` / `FinalAuditBatchResponse`）、`pipelines/harness_cli.py`、`tests/test_harness_cli.py` | 统一入口 `python -m wqb_harness.pipelines.harness_cli` 支持 `status`、`prepare-seeds` / `ingest-seeds`、`enhance`、`prepare-audit` / `ingest-audit`、`kb-sync` / `kb-query` / `kb-prepare-clean` / `kb-ingest-clean`、`prepare-optimize` / `ingest-optimize`、`prepare-distill` / `ingest-distill`；严禁暴露或调用 `submit_alpha`。 |
| **Task 3**（双层知识库 & 语料同步） | `kb/playbooks/GLOBAL_general.md`、`kb/blockers/.gitkeep`、`kb/external/.gitkeep`、`core/kb_store.py`、`core/kb_sync.py`、`tests/test_kb_store.py` | **Layer 1**：Obsidian 原生兼容 Markdown 处方与 Blocker 读写（临时文件 + `os.replace` 原子写盘），预置 6 条核心症状基线处方；**Layer 2**：纯内置 SQLite FTS5（BM25 + `log1p(vote_count)` 权威度 + 时间衰减 + AEGIS Top-5 核心 + 2 篇随机探索），零重型依赖（未安装 PyTorch / Docker / Selenium）；双通道同步（`wqb_cli` 桥接缺失时优雅提示 + 本地 `.sqlite`/`.json`/`.md` 通用导入 + 零 Key 清洗桥接）；统一路由总返回处方数严格 ≤ 5 并附带匹配 Blocker。 |
| **Task 4**（症状诊断 & 3+1 约束优化） | `pipelines/symptom_optimizer.py`、`tests/test_symptom_optimizer.py` | `diagnose_alpha_symptoms` 确定性映射 RA 报错/低 Margin/潜力弱 Sharpe；`prepare-optimize` 查库注入 ≤5 处方 + Blocker + ≤15 干净伴随字段；`ingest-optimize` 回测前零额度强校验（恰好 3 `convergent` + 1 `exploration`、真 `prescription_id`、禁 Blocker、AST/同轴双中和/90天禁词/MD5 去重、单母本上限 2 轮），通过后 Exact-4 送测并实时触发 Delta Gate。 |
| **Task 5**（Delta Gate & 自动知识沉淀） | `pipelines/delta_distiller.py`、`tests/test_delta_distiller.py` | `evaluate_delta_gate` 校验条件 A（RA 归零且 Sharpe 不降超 0.05）或条件 B（`delta_sharpe >= 0.25` 且 `delta_margin >= 2.0 bps`）且 SelfCorr 恶化 ≤ 0.10；负向连续 3 次失败零 LLM 自动晋升并原子写入 `kb/blockers/{REGION}_blockers.md`；`prepare-distill` / `ingest-distill` 原子写入 `kb/playbooks/{REGION}_{CATEGORY}.md` 并立即生效。 |
| **Task 6**（全量回归 + 9 步闭环演练） | `tests/test_harness_cli.py`（`test_full_9_step_zero_key_dry_run_closed_loop`）、`pipelines/run_phase2.py`（`DryRunWQBAdapter` 跨调用无碰撞确定性 8 位 ID） | 59/59 全量单测 PASS；零 Key 9 步 `--dry-run` 闭环跑通并完成 Layer 1 自证检索命中。 |

---

## 2. SQLite 生产库幂等迁移确认

对生产库 `wqb_harness/data/wqb_state.db` 实测验证结果：
```text
tables: ['alphas_record', 'blocker_streaks', 'optimization_runs', 'os_alphas_pnl', 'seed_signals', 'sqlite_sequence', 'submitted_field_usage']
usa_os_pnl: 40 distinct_fields: 29
```
- 新增表 `optimization_runs`（含 `idx_opt_parent`、`idx_opt_distill`）与 `blocker_streaks` 已幂等创建；
- **原有 40 条 USA 活跃 OS Alpha PnL 与 29 个已提交字段记录 100% 完好无损**；
- `--dry-run` 严格隔离至 `wqb_harness/data/wqb_dry_run_state.db`（单测使用 `tmp_path`），零污染生产库。

---

## 3. `pytest -v wqb_harness/tests/` 完整回归结果

原有 43 项（Phase 1 + Phase 2）+ 本次新增 16 项（Phase 2.5 & Phase 3），共 **59/59 100% PASS**：

```text
============================= test session starts =============================
platform win32 -- Python 3.12.14, pytest-9.2.0, pluggy-1.7.0 -- D:\Brian 打工人\.venv\Scripts\python.exe
cachedir: .pytest_cache
rootdir: D:\Brian 打工人
configfile: pyproject.toml
collecting ... collected 59 items

wqb_harness/tests/test_ast_corrector.py (6/6) .......................... PASSED
wqb_harness/tests/test_delta_distiller.py (3/3) ........................ PASSED
wqb_harness/tests/test_enhancer.py (4/4) ............................... PASSED
wqb_harness/tests/test_final_auditor.py (2/2) .......................... PASSED
wqb_harness/tests/test_gates.py (5/5) .................................. PASSED
wqb_harness/tests/test_harness_cli.py (4/4) ............................ PASSED
wqb_harness/tests/test_kb_store.py (3/3) ............................... PASSED
wqb_harness/tests/test_llm_client.py (4/4) ............................. PASSED
wqb_harness/tests/test_local_corr.py (4/4) ............................. PASSED
wqb_harness/tests/test_run_phase2.py (2/2) ............................. PASSED
wqb_harness/tests/test_seed_generator.py (2/2) ......................... PASSED
wqb_harness/tests/test_storage.py (5/5) ................................ PASSED
wqb_harness/tests/test_symptom_optimizer.py (3/3) ...................... PASSED
wqb_harness/tests/test_task_exchange.py (3/3) .......................... PASSED
wqb_harness/tests/test_wqb_adapter.py (9/9) ............................ PASSED

============================= 59 passed in 15.42s =============================
```

---

## 4. 零 Key 全链路 `--dry-run` 9 步闭环演练日志摘要

由 `test_full_9_step_zero_key_dry_run_closed_loop` 自动驱动完整 9 步 CLI 命令（0 API Key、0 实盘额度消耗）：

1. **`prepare-seeds --max-field-batches 1 --dry-run`**：拉取 8 字段 → 过滤低覆盖后保留 7 字段（仅 `id` + `description` 两键）→ 写出 `seed_task_*.json`。
2. **宿主写 `seed_result_*.json` → `ingest-seeds --dry-run`**：4 条裸信号草稿经 AST 校验 + `fund_vec_rev` 自动展开为 3 条标量表达式 → 共入库 6 条 `PENDING` 种子，任务对自动归档。
3. **`enhance --max-sims 12 --dry-run`**：消耗 12/12 额度完成 Tier 0 & Tier 1 确定性增强，产出 7 条 `PROMISING` 候选并触发早停。
4. **`prepare-optimize --dry-run`**：自动选中高潜母本（诊断症状 `WEAK_SHARPE_WITH_POTENTIAL`），查库注入处方菜单与伴随字段，写出 `opt_task_*.json`。
5. **宿主写 `opt_result_*.json`（3 收敛 + 1 探索）→ `ingest-optimize --max-sims 4 --dry-run`**：通过 3+1 槽位、处方白名单、Blocker 与 AST/MD5 校验，消耗 4 额度 Exact-4 送测，4 条子代均通过 Delta Gate Condition B（`delta_gate_passed_count=4`）。
6. **`prepare-distill --dry-run`**：扫描 `delta_gate_passed=1 AND distilled=0`，导出 4 条突破记录到 `distill_task_*.json`。
7. **宿主写 `distill_result_*.json` → `ingest-distill --dry-run`**：原子写入 `kb/playbooks/USA_fundamental.md`（处方 `winsorize_std3+group_rank_ind`），并将对应 `optimization_runs.distilled` 置 1。
   - **闭环自证验证**：紧接着执行 `kb.retrieve_for_symptom("USA", "fundamental", symptom_code)`，**立即在 Layer 1 命中刚沉淀的新处方**（`layer1_prescriptions` 从 6 增至 7）。
8. **`prepare-audit --max-sims 4 --skip-prod-corr --dry-run` → 宿主写 `audit_result_*.json` → `ingest-audit --dry-run`**：成对 Exact-4 Rank/Sign 筛选出 2 条硬门禁幸存者，完成双面辩论校验（≥2 条反面质疑）并导出 `phase2_review_USA_fundamental6_*.md` + `.csv`，全程零 `submit_alpha` 调用。
9. **`status --dry-run`**：输出完整 JSON 看板（`pending_tasks=[]`、`kb_stats.layer1_prescriptions=7`、各 Tier 统计与剩余待办种子数一致）。

---

## 5. 本机 `wqb_cli` 探测状态与本地语料接入指引

- **探测结果**：本机 `PATH` 中未检测到 `wqb` 可执行命令（`wqb_cli=False`）；SQLite 内置 `FTS5` 已确认可用（`FTS5_OK=True`）。
- **接入方式（任选其一，均零重型依赖）**：
  1. **通道 A（安装 `untuitivist/wqb_cli`）**：在虚拟环境安装 `wqb-cli` 后直接运行：
     ```powershell
     .\.venv\Scripts\python.exe -m wqb_harness.pipelines.harness_cli kb-sync
     ```
  2. **通道 B（直接导入已有本地论坛/知识库语料）**：你旧项目 `D:\打工人` 中已有整理好的论坛学习笔记 / Markdown 文档，可直接指定目录导入建立 Layer 2 FTS5 索引，再走零 Key 清洗提炼：
     ```powershell
     .\.venv\Scripts\python.exe -m wqb_harness.pipelines.harness_cli kb-sync --source-dir "<本地语料目录>"
     .\.venv\Scripts\python.exe -m wqb_harness.pipelines.harness_cli kb-prepare-clean --limit 20
     # 宿主 AI 写回 kb_clean_result_*.json 后：
     .\.venv\Scripts\python.exe -m wqb_harness.pipelines.harness_cli kb-ingest-clean --result "<result_path>"
     ```

---

## 6. 工程发现与待架构师确认事项

1. **Dry-Run 跨进程 Alpha ID 无碰撞修复**：在 9 步分步 CLI 演练中发现原 `DryRunWQBAdapter` 的自增计数 ID（`DRY00001`）在跨命令调用时会重复，已升级为基于表达式与完整参数哈希的确定性 8 位 ID（`DRY<5位HEX>`），彻底消除跨步演练时的 ID 冲突。
2. **首次实盘运行建议（无需任何 LLM API Key）**：
   - 现在任意 AI Harness（Antigravity / Claude Code / Codex / Cursor）打开 `d:\Brian 打工人\wqb_harness` 读取 `AGENTS.md` 后，即可直接以零 Key 模式执行真实 WQB 工作流（例如从 `prepare-seeds --region USA --delay 1 --universe TOP3000 --dataset fundamental6 --max-field-batches 1` 开始，由当前对话窗口直接思考写回 `seed_result_*.json`）；
   - 本阶段未发起任何真实 WQB 回测，等待架构师验收与你的指令后启动首次受控实盘探索（`--max-sims 16`）。
