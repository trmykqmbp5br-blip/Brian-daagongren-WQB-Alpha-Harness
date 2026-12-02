# WQB Alpha Harness 代码审查、去 Exact-4 重构与 AGENTS.md 改版方案（最终确认版）

> **审查范围**：Google Drive [`wqb_harness_sync`](https://drive.google.com/drive/folders/1JV5giJHngDsYb6R12CSFoA2G6z3K1ymS)（2026-12-02 最新代码）及 [`AGENTS.md`](https://drive.google.com/file/d/1GnKzwivjT7NS4tFbMcFji2VQRQwymLRT/view?usp=drivesdk)，对照 [`kb_drive_export 知识库`](https://notebook.google.com/notebook/2d122235-bb22-407a-9b97-b65a66de41c4)（[`00_core_rules`](https://docs.google.com/document/d/1GOBdfsypbCoVavFpJjANwcvICzgWZoMu6s7Y0rD3rCs) + 1–12 卷）以及 NotebookLM 导入失败、已直接从 Drive 通读的第 13 卷 [`forum_insights_13.md`](https://drive.google.com/file/d/1t3P3F5eD6mH5GXRVOQRqs6VTAeYZS6Tv/view?usp=drivesdk)。
> **说明**：本文件仅提供落地修改方案，**未修改任何云端文件**。

---

## 一、已确认核心决策与总体结论

| 决策项 | 最终拍板口径 |
| :--- | :--- |
| **每日提交额度账本（A1）** | 按平台规则改为**全账户跨区域共享（4 Regular + 1 Super / 美东日）**，取消按 `region` 隔离计数 |
| **过期 ProdCorr（A2 TTL=24h）** | 超过 24h 过期后由 `prodcorr-daemon` **自动重新排入队列重测**（优先级低于未测新候选） |
| **批量回测上限（彻底去 `Exact-4`）** | 废除全仓库 `EXACT_BATCH_SIZE = 4` 硬编码，改为按区域可配的弹性范围 `2..10`：**非 GLB 单区默认 `10` 条/批**，**GLB 单独覆写 `4–5` 条/批**；业务层 3+1/6+2 槽位与传输层批大小解耦 |
| **`AGENTS.md` 轻量化边界** | 严守 `<= 3072 bytes`（定稿压在 **~2,200 bytes**，防轻量 AI 读取截断）；顶层仅留主干流程、核心新命令、硬红线、**提交前强制去冗余消融（Ablation）**与下层索引指针，其余论坛细则统一下沉到 `kb/` 分册 |

**代码落地评估**：25 个最新 `.py` 文件与 `settings.yaml` 均通过语法检查，BUG-01~09 与 RISK-10 主体实现扎实；但上线前需先修掉 **3 个 P0 阻断 Bug**，并完成 **5 个 P1 重构/修复（含彻底去 `Exact-4`）**。

---

## 二、任务 1：代码改动审查与定点修复清单

### 1. P0 级阻断 Bug（上线前必须修复）

#### [P0-1] 提交账本（`submit_ledger`）5 处联动缺陷
- **涉及文件**：[`core/storage/submit.py`](https://drive.google.com/file/d/102rzcZ5IU_3nhDbp47Tr3p_1_VbtQ4Iv/view?usp=drivesdk)（L38, L58）、[`core/storage/schema.py`](https://drive.google.com/file/d/10NvbYk8TAtqOwCxXJHW68HaRoOmZmh_N/view?usp=drivesdk)（L265–266）、[`pipelines/alpha_submitter.py`](https://drive.google.com/file/d/14X-Dd9bhI7YBhXBkOpdRuaonpH220XtE/view?usp=drivesdk)（L104, L354–431）、[`pipelines/harness_cli.py`](https://drive.google.com/file/d/164nZweDUbQlOVARQ95QmSKvYKYSJeR17/view?usp=drivesdk)（L1125–1129）
- **问题定位**：
  1. **时区错位**：`alpha_submitter.py` 调用账本时未传 `quota_date`，`submit.py` 回退为 UTC 日期；而 `harness_cli submit-ledger` 用 `QuotaGuard.today()`（美东日），每天北京时间 08:00–13:00 读写错天。
  2. **CLI 查询恒返回 0**：`harness_cli.py` L1129 写成 `st.submission_slots_used(region=args.region or "", quota_date=day)`，不传 `--region` 时执行 `WHERE region = ''`，永远返回 `0`。
  3. **按区隔离违背平台规则**：`submission_slots_used` 强制过滤 `WHERE region = ?`，导致多区提交时误以为每区各有 4 个名额。
  4. **重试触发 `UNIQUE` 丢账**：`schema.py` L265 建了 `UNIQUE(quota_date, alpha_id, slot_kind)`，而 `submit.py` L39 用裸 `INSERT`。同一 `alpha_id` 当天首次 `FAILED` 后重试成功，会抛 `IntegrityError` 并被 `alpha_submitter.py` L389 静默吞掉，成功额度漏记。
  5. **200/201 验证失败漏记 `AMBIGUOUS`**：`alpha_submitter.py` L369–403 若平台已返回 200/201 但 `verify_alpha` 返回 `False`，既未记 `SUBMITTED` 也未记 `AMBIGUOUS`，破坏 A5 防双花。
- **修复方案**：
  - 所有调用统一传 `QuotaGuard(storage, full_cfg).today()` 作为 `quota_date`。
  - `submission_slots_used(..., region: str | None = None)` 默认全账户跨区统计（仅显式传非空 `region` 时才按区过滤）；`alpha_submitter.py` 预检按全账户统计。
  - `record_submission` 改为 `INSERT INTO submit_ledger (...) VALUES (...) ON CONFLICT(quota_date, alpha_id, slot_kind) DO UPDATE SET outcome=excluded.outcome, http_status=excluded.http_status, notes=excluded.notes, created_at=CURRENT_TIMESTAMP`。
  - `http_status in (200, 201)` 但 `not v.verified` 分支补记 `outcome="AMBIGUOUS"`。

#### [P0-2] A2 ProdCorr 24h TTL 闭环断裂
- **涉及文件**：[`pipelines/prodcorr_daemon.py`](https://drive.google.com/file/d/1S-eKV85_7KeAY34hDATdxbOifiYWoGgG/view?usp=drivesdk)（L366, L478–481）、[`pipelines/payout_ranker.py`](https://drive.google.com/file/d/1ZyfXLG9N_wnHLSUmNn2epEUyHxvyvq8B/view?usp=drivesdk)（L497–502）、[`pipelines/alpha_submitter.py`](https://drive.google.com/file/d/14X-Dd9bhI7YBhXBkOpdRuaonpH220XtE/view?usp=drivesdk)（L69, L129–130）
- **问题定位**：`payout_ranker` 会把过期或 `prod_corr_at IS NULL` 的候选踢出 Tier A，但 `prodcorr_daemon` 仍写死 `AND prod_corr IS NULL` 永远不重测，造成永久滞留 Tier B；同时 `alpha_submitter` 未查 `prod_corr_at` 且硬编码 `0.70`。
- **修复方案**：
  - `prodcorr_daemon.py` 查询放宽为 `(prod_corr IS NULL OR prod_corr_at IS NULL OR prod_corr_at < ?)`（cutoff = `now - pc_ttl_hours(cfg)`），排序改为 `ORDER BY (prod_corr IS NOT NULL) ASC, <现有综合分> DESC`（新候选优先，过期高分候选次之）。
  - `alpha_submitter.py` 补查 `prod_corr_at`，接入 `is_prod_corr_fresh` 与 `pc_hard_max(full_cfg)`。

#### [P0-3] Windows 缺少 `tzdata` 导致 `ZoneInfo("America/New_York")` 静默退化回 UTC
- **涉及文件**：[`core/quota.py`](https://drive.google.com/file/d/1go38Q3iPcMD0KIPyxZi7EO2IJTeVHBQC/view?usp=drivesdk)（L8, L226–229, L263–267）
- **修复方案**：在本地 Windows venv 执行 `pip install tzdata` 并写入 `requirements.txt`；`QuotaGuard.__init__` 启动时显式校验 `ZoneInfo`，缺失时输出 `ERROR` 级别告警，避免静默回退 UTC。

---

### 2. P1 级核心重构与高风险 Bug

#### [P1-1] 彻底废除 `Exact-4` 硬编码，重构为按区域可配的弹性 `2..10` 批处理
- **改造原则**：将 **AI 业务槽位**（Station 2 的 3+1 / 6+2）与 **底层回测传输批大小**（`batch_size`）彻底解耦；非 GLB 单区默认 **10 条/批**，GLB 单独覆写 **4–5 条/批**，适配层允许 `2 <= len(exprs) <= region_max_batch`（4/8/10 条均可直接发，零碎单）。
- **6 处精确改造点**：
  1. **[`config/settings.yaml`](https://drive.google.com/file/d/1qKfXLPBEOpHQ_ljlVPfMNtqADfwEcvyT/view?usp=drivesdk)**（L20）：废除 `exact_batch_size: 4`，改为 `min_batch_size: 2`、`default_batch_size: 10`、`max_batch_size: 10`，并在 `regions.GLB` 下单独覆写 `batch_size: 5`（或 `4`）。
  2. **[`core/wqb_adapter.py`](https://drive.google.com/file/d/1MjulibVmjRLEyJ86IZUQBXzDysj-h5vq/view?usp=drivesdk)**（L753–760, L836）：将 `len(expressions) != required_size` 改为 `not (min_size <= len(expressions) <= max_size)`；子任务数校验改为 `len(children) != len(expressions)`。
  3. **[`pipelines/payout_common.py`](https://drive.google.com/file/d/1jG9wtlYU9txGFPxmZKjw0zDIbu0ilThf/view?usp=drivesdk)**（L36, L180–238）：删除全局常量 `EXACT_BATCH_SIZE = 4`，新增 `resolve_batch_size(cfg, region) -> int`；`pack_exact_batches()` 按 `batch_size` 切片，`load_wave_batches()` 校验 `2 <= len(exprs) <= max_batch_size`。
  4. **[`pipelines/wave_executor.py`](https://drive.google.com/file/d/1u3MPIn-40W_ZIuizAeyIasIpDwp5-kd3/view?usp=drivesdk)**（L131, L155, L235, L286, L316, L325）：去重 SQL 改为动态占位符 `','.join('?' * len(md5s))`；`quota.try_reserve / commit / release` 全部按实际 `len(exprs)` 记账；`_validate_max_sims` 取消 `% 4 == 0` 强校验（改为 `val >= 2`）；`_merge_carry_batches` 按 `resolve_batch_size(cfg, region)` 合并。
  5. **上游 4 个打包器**（[`hypothesis_compiler.py`](https://drive.google.com/file/d/1cI8NKLdEVwDQUoRBlymhEWjauoWvxiM7/view?usp=drivesdk)、[`seed_generator.py`](https://drive.google.com/file/d/1M2i-8QgpyyJxJphD2bRYCOpRyUTam6Zi/view?usp=drivesdk)、[`quick_promoter.py`](https://drive.google.com/file/d/1XGuaEZovnWCKXmCd4Cnqlt2ObR7Y5IlW/view?usp=drivesdk)、[`auto_evolve_payout.py`](https://drive.google.com/file/d/13LEaM3DHnKDxqv2aIH0hOChGzUyM3zZK/view?usp=drivesdk)）：统一调用 `resolve_batch_size(cfg, region)`，`total_sims` 改为 `sum(len(b["expressions"]) for b in batches)`。
  6. **[`pipelines/symptom_optimizer.py`](https://drive.google.com/file/d/142Ttr24CnvB6unf8j8lsJLcWve9ley0x/view?usp=drivesdk)**（L732）：取消将 8 槽强拆成两次 4 条的循环，直接整批提交（4 条或 8 条一次 POST）。

#### [P1-2] `WorkQueue` 多进程启动竞态
- **涉及文件**：[`pipelines/wave_executor.py`](https://drive.google.com/file/d/1u3MPIn-40W_ZIuizAeyIasIpDwp5-kd3/view?usp=drivesdk)（L68–69, L437–467）
- **修复方案**：父进程在 `Popen` 循环前先写 `claim_file.write_text("0\n", encoding="utf-8")`；`WorkQueue.__init__` 改用 `open(self.path, "x")` 原子创建并捕获 `FileExistsError`，彻底杜绝多子进程启动覆写导致 Batch 0 重复提交。

#### [P1-3] `family_strategy` 接线不完整
- **涉及文件**：[`pipelines/harness_cli.py`](https://drive.google.com/file/d/164nZweDUbQlOVARQ95QmSKvYKYSJeR17/view?usp=drivesdk)（L397, L426）、[`pipelines/prodcorr_daemon.py`](https://drive.google.com/file/d/1S-eKV85_7KeAY34hDATdxbOifiYWoGgG/view?usp=drivesdk)（L478–480）、[`core/gates.py`](https://drive.google.com/file/d/1enYk5G74GcfiyifESHcTfma8i24nK4wU/view?usp=drivesdk)（L631–633）
- **修复方案**：`rank-payout` 与 `portfolio-health` 的 `--max-pair-corr` 默认值改为 `None`（使其读取 YAML 的 `family_strategy.self_corr_hard_max`）；其余硬编码 `0.70`/`0.55` 统一改调 [`core/corr_policy.py`](https://drive.google.com/file/d/1cMOvZOJe2JnRkii5pEKezKs4EhUJaijz/view?usp=drivesdk)。

#### [P1-4] `osmosis_allocator.py` 两处计分 Bug
- **涉及文件**：[`pipelines/osmosis_allocator.py`](https://drive.google.com/file/d/1DW3bSEscIZ4Me97BRkBs9q2a-X9it1J2/view?usp=drivesdk)（L63–65）
- **修复方案**：`pc is None` 改为保守折价（如 `0.5`，不可给满分 `1.0`），并改用 `pc_hard_max(full_cfg)` 替代硬编码 `0.70`；`turnover` 增加百分数归一化（`> 2.0` 除 100），避免百分数口径把分数打骨折。

#### [P1-5] `QuotaGuard` 与 `replacement_radar` 缺口
- **涉及文件**：[`core/quota.py`](https://drive.google.com/file/d/1go38Q3iPcMD0KIPyxZi7EO2IJTeVHBQC/view?usp=drivesdk)（L78–80, L283–300）、[`pipelines/replacement_radar.py`](https://drive.google.com/file/d/11E7-8feM1cHhhb92imXVhA5fGOh5rlre/view?usp=drivesdk)
- **修复方案**：`QuotaGuard.try_reserve()` 联动 `server_remaining()`，且 `_server_reset_seconds_from_headers` 若 `raw > 1e9` 按 Unix Epoch 解析；`replacement_radar` 补齐 `vf_decline_consecutive_periods` 或在 YAML 注释标明暂未启用。

### 3. P2 级清理项
- **[P2-1]** [`pipelines/handoff.py`](https://drive.google.com/file/d/1BXlyieQtzwe9QyrqVgwcUbXJZWHI4EMt/view?usp=drivesdk) L135 过滤 `inflight_batches` 时补上 `'CANCELLED_TIMEOUT'`（对应 [`core/wqb_adapter.py`](https://drive.google.com/file/d/1MjulibVmjRLEyJ86IZUQBXzDysj-h5vq/view?usp=drivesdk) L831/895）。
- **[P2-2]** [`config/settings.yaml`](https://drive.google.com/file/d/1qKfXLPBEOpHQ_ljlVPfMNtqADfwEcvyT/view?usp=drivesdk) 注释标明 `family_strategy.self_corr_hard_max (0.5)` 优先于 `correlation.self_corr_max (0.6)`。
- **[P2-3]** 将根目录临时脚本（`_author_*` / `_tmp_*` / `_mega_run.sh`）归档，避免污染同步目录。

---

## 三、任务 2：`AGENTS.md` 逐条规则 vs 全量知识库核对表（分层归属）

| 规则 / 经验项 | 知识库核对与出处 | 最终归属层 |
| :--- | :--- | :--- |
| **4-Station 控制反转 + 盖章信封** | 完全一致（[`forum_insights_12`](https://docs.google.com/document/d/1DYU_KZN6V8TyV4TB60fmmwd7X1ubuBLmHT_tMW9vl6k)、[`13` 帖 45182799569559](https://drive.google.com/file/d/1t3P3F5eD6mH5GXRVOQRqs6VTAeYZS6Tv/view?usp=drivesdk)） | **顶层 `AGENTS.md`** |
| **提交前强制去冗余消融（Ablation）** | 新增核心纪律（[`forum_insights_13` 帖 45021240872855](https://drive.google.com/file/d/1t3P3F5eD6mH5GXRVOQRqs6VTAeYZS6Tv/view?usp=drivesdk)：提交前测试删冗余算子/字段/非必要回填，压低 Genius 均算子/均字段） | **顶层 `AGENTS.md`** |
| **弹性 Multi-Sim 批上限（非 GLB 10 / GLB 4–5）** | 替换过时的 `Exact-4`（[`forum_insights_04`](https://docs.google.com/document/d/1R0TZx7wHBKKgjjlxFpSiKne3FXbzJ4LmCBz3Z9UGCF0)、[`06`](https://docs.google.com/document/d/1kpTrXsK3TWTuixJdJ4x5zkeqUt7qzFUNBQ-o17Lx5rQ)、[`09`](https://docs.google.com/document/d/1qGCHY5kQMWj0gToz1wtRHgQmZDzB1XvEWIXxkDi8c8U)、[`13` 帖 45324233283863](https://drive.google.com/file/d/1t3P3F5eD6mH5GXRVOQRqs6VTAeYZS6Tv/view?usp=drivesdk)） | **顶层 `AGENTS.md`** |
| **新框架核心命令与硬红线（全账户 4+1、24h TTL、Genius 硬否决、`AMBIGUOUS`）** | 完全一致（[`forum_insights_13` 帖 44790178030487](https://drive.google.com/file/d/1t3P3F5eD6mH5GXRVOQRqs6VTAeYZS6Tv/view?usp=drivesdk)） | **顶层 `AGENTS.md`** |
| **`[Power Pool + ATOM]` 不占纯 PPA 配额 + ATOM 低换手 0.85 折** | [`forum_insights_13` 帖 44941181410455 & 44770798147735](https://drive.google.com/file/d/1t3P3F5eD6mH5GXRVOQRqs6VTAeYZS6Tv/view?usp=drivesdk) | **下沉 `kb/` 分册** |
| **Pyramid 每桶满 3 个即切换 + 单 Alpha <=2 类 + 单库 <=30% + `inst_pnl`/`convert` 破 ATOM** | [`forum_insights_02`](https://docs.google.com/document/d/1CKYJuQ_XRm6Svdzh0jKmuoeQHJwRYQGjzkM49XhpVrA)、[`04`](https://docs.google.com/document/d/1R0TZx7wHBKKgjjlxFpSiKne3FXbzJ4LmCBz3Z9UGCF0)、[`09`](https://docs.google.com/document/d/1qGCHY5kQMWj0gToz1wtRHgQmZDzB1XvEWIXxkDi8c8U)、[`13` 帖 44652372076183](https://drive.google.com/file/d/1t3P3F5eD6mH5GXRVOQRqs6VTAeYZS6Tv/view?usp=drivesdk) | **下沉 `kb/` 分册** |
| **表达式卫生法 + `decay` 优先于 `ts_mean` + 12.5% 换手底板 + `maxTrade=OFF`** | [`forum_insights_08`](https://docs.google.com/document/d/1rqPuJYgD72WXrysz4s-5dqSC3hZE0kCkVVmD73oYr6s)、[`12`](https://docs.google.com/document/d/1DYU_KZN6V8TyV4TB60fmmwd7X1ubuBLmHT_tMW9vl6k)、[`13` 帖 44994625571223 & 45082294389911](https://drive.google.com/file/d/1t3P3F5eD6mH5GXRVOQRqs6VTAeYZS6Tv/view?usp=drivesdk) | **下沉 `kb/` 分册** |
| **降 PC 路径 + 算子形态 N>=3 认知驱动 + 100–200 轮四选一分岔 + Zero-IS 盲审 + AQP 80% 描述** | [`forum_insights_13` 帖 45405352529175 / 44697450438039 / 45053352715415 / 44862805719575](https://drive.google.com/file/d/1t3P3F5eD6mH5GXRVOQRqs6VTAeYZS6Tv/view?usp=drivesdk) | **下沉 `kb/` 分册** |
| **GLB 区域专项规则（无 D0、唯一支持 `COUNTRY`、三区 Sharpe >=1、批大小 4–5）** | [`WorldQuant BRAIN: GLB PPA 与 Theme 主题解析`](https://notebook.google.com/notebook/2d122235-bb22-407a-9b97-b65a66de41c4)、[`forum_insights_09`](https://docs.google.com/document/d/1qGCHY5kQMWj0gToz1wtRHgQmZDzB1XvEWIXxkDi8c8U)、[`12`](https://docs.google.com/document/d/1DYU_KZN6V8TyV4TB60fmmwd7X1ubuBLmHT_tMW9vl6k) | **下沉 `kb/` 分册** |

---

## 四、新版极简轻量化 `AGENTS.md` 定稿（约 2,180 bytes，防轻量 AI 截断）

> 体积远低于 `3072 bytes` 红线；所有易变阈值以 `config/settings.yaml` 为唯一权威源，所有实战细则按需查阅下层 `kb/`。

```markdown
# WQB Alpha Harness — Embedded-AI Conductor Handbook

## 1. Inversion of Control (Python Track, Embedded AI)
Python (`next-action` / `daemon`) is the sole state-machine controller. AI NEVER floats outside the harness, NEVER hand-writes unsealed `wave.json` or raw `spec.json`, and ALWAYS operates inside sealed `TaskEnvelope`s (`workspace/tasks/`, SHA-256 `envelope_sha256`):
1. **Station 1 (`prepare-hypothesis` / `prepare-seeds` -> `ingest-*`)**: Economic thesis, falsification rule & KB citations from sanitized fields + Pyramid KB + RELAY 60-line feedback. `custom_templates` supports `{name: template}`.
2. **Station 2 (`prepare-evolve` / `prepare-optimize` -> `ingest-*`)**: Rule B pair vetting + KB-prescribed 3+1/6+2 surgery (`convergent` citing `prescription_id` + `exploration`, honoring `blockers`, fresh `prod_corr`, Top-5/Random-20 benchmarks).
3. **Station 3 (`prepare-audit` -> `ingest-audit`)**: Two-sided skeptical debate (`>=2` risks) + **pre-submit redundancy ablation** (run `compress-expr` & test dropping non-essential ops/fields before sign-off) + 3-part `platform_description` -> `PENDING_REVIEW`.
4. **Station 4 (`prepare-distill` -> `ingest-distill`)**: Evidence-backed `DeltaGate` breakthroughs (`alpha_id`) -> reusable `{x}` Playbooks.
Use `solve-task --task <path> --ingest` for `auto_llm` / `agy` execution.

## 2. Single-Trunk State & Ops Toolkit
`QUICK_CANDIDATE` (`run-wave` QUICK) -> `PROMISING` (`promote-quick` + FULL 0-FAIL, `dsr`, `portfolio_score`, `family_id`) -> `PENDING_REVIEW` (`FinalAuditor` + Ablation) -> `APPROVED` (`submit-alpha --i-authorize-submit`).
- **Ops**: `sync-quota`, `submit-ledger` (account-wide 4 Regular + 1 Super / US-Eastern day), `rank-payout` (MWIS `abs(corr)`), `osmosis-plan`, `replace-radar`, `handoff --write` (`S_A/S_P/S_H`, `ATOM_RECOVERY_PRIORITY`).
- **Detailed Rules (Load On Demand)**: All thresholds live in `config/settings.yaml` (single source of truth). Read `kb/` playbooks & rulebooks on demand for PPA+ATOM dual-tag rules, Pyramid 3-per-bucket diversity, expression hygiene, `decay` vs `ts_mean`, `maxTrade`, AQP descriptions, operator-diversity N>=3, and GLB specifics.

## 3. Hard Redlines
- `WQBAdapter` NEVER exposes `submit_alpha`; only `submit-alpha --i-authorize-submit` submits live (gated by Genius Net-Impact, non-null `margin`, fresh `prod_corr` TTL<=24h with daemon re-check on expiry, and account-wide daily ledger; uncertain POSTs mark `AMBIGUOUS` — NEVER blindly retry).
- Live `run-wave` rejects unsealed waves (`batch_seal`); live `compile-spec` requires `envelope_sha256`.
- Multi-sim batching per `settings.yaml` (`2..10`: `10` for single regions, `4–5` for `GLB`; never single-sim), 90d field ban, no stacked weapons, no fake ProdCorr `0.0`, keep `AGENTS.md <= 3072` bytes.
```

---

## 五、下沉到 `kb/` 分册的待补充细则清单

建议在 `kb/rules/`（或 `00_core_rules.md` 对应章节）下按主题拆成短文件，供 `build_pyramid_context` 按需注入，不占 `AGENTS.md` 空间：

1. **`kb/rules/routing_and_genius.md`（赛道、金字塔与六维）**：
   - `[Power Pool + ATOM]` 双标不受纯 PPA 每日 1 个 / 每月 10 个限制，且享 ATOM 免 `IS-Ladder`（低换手 `<30%` 阈值再打 0.85 折）；
   - 每个 Pyramid 桶（`region × delay × category`）站满 **3 个**即切换新桶，单 Alpha 最多 **2 个数据类别**，单数据集/区域占比 **≤30%**；
   - `inst_pnl()` / `convert()` 隐式引入 `pv1` 破坏 ATOM；Genius 六维中 `ts_backfill` / `group_backfill` 免计，公式内写 `industry`/`sector` 会拉高 `Fields per Alpha`（优先用 `settings.neutralization`），`Fields used` 跨区同名不重复计。
2. **`kb/rules/expression_hygiene_and_tuning.md`（卫生法、调优与降 PC）**：
   - 禁信号组合位常数权重（`0.5*a+0.5*b`）与 `+0.001` 偏移；禁裸 `VECTOR`（必先 `vec_*`）；`group_backfill <= 2`；
   - 降换手优先 `settings.decay`（平滑仓位不稀释当日信息且不占算子，目标换手 15–25%）而非公式套 `ts_mean`；Turnover < 12.5% 后继续压换手不再改善 Fitness 分母；
   - 慢信号遇到 2Y-Sharpe 跷跷板先测 `maxTrade=OFF`（ASI 除外）；
   - 降 PC 靠改持仓构成（`trade_when`/`if_else`、60–90d 变化量）或换中性化 + `quantile(driver='gaussian')`，单改窗口无效。
3. **`kb/rules/agent_discipline_and_aqp.md`（防漂移、止损与 AQP 描述）**：
   - 算子无安全/危险之分，不熟先查 `operators_registry.json` + 单腿探针；探针批要求 `算子形态 N >= 3`，连续 3 批 `N=1`（非近门攻关）强制换主算子族；
   - 每 100–200 次模拟强制四选一（优化 / 跨轴迭代 / 升阶 / 斩线），禁止“继续观察”；
   - Station 3 审计建议采用 Zero-IS 盲审（先验审逻辑与量纲，防确认偏差）；
   - AQP 描述（80% 评分）按“匹配（字段→算子→参数理由→方向）+ 唯一性 + 三段式假设（谁在犯错/为何没被套利/多久修正）”撰写，不按 IS Sharpe 排参赛件。
4. **`kb/rules/region_glb.md`（GLB 区域专项）**：
   - 无 D0（仅 D1）、唯一支持 `COUNTRY` 中性化、须同时满足 AMER / APAC / EMEA 三区 Sharpe >= 1；
   - Multi-sim 1 个任务占 2 个并发槽，单批固定控制在 **4–5 条**，禁止 10 条打满。
