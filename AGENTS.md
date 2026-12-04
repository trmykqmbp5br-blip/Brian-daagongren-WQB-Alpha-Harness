# WQB Alpha Harness — 全局宪法（AGENTS.md）

> 唯一入口：`uv run wqb <subcommand>`（见 `wqb_harness/cli.py`）。宪法管底线、CLI 做统一出口；
> 所有数值阈值以 `wqb_harness/config/settings.yaml` 为唯一权威源；细则按需读 `wqb_harness/kb/rules/`。
> 本文件 ≤ 18,432 字节（防静默截断）；9 个 `.agents/skills/<name>/SKILL.md` 各 ≤ 100 行。
> 硬红线：**永不自动提交 Alpha**——人工确认台是唯一提交出口（`--i-authorize-submit`）。

## 1. 不变量与技能路由

### 1.1 五条不变量（每步都必须成立）
1. **事实落盘、索引进会话**：原始回测 JSON 只写 `campaigns/<id>/batches/`；对话里只读 `alpha-index.tsv`
   单行索引与 `CURRENT.json` 快照（≤20KB + SHA256），绝不把大 JSON / 逐日 PnL 读进上下文。
2. **唯一控制平面**：AI 只在 CLI 子命令与 sealed `TaskEnvelope` 内行动；不手写未封印 wave/spec，
   不绕过 `wqb precheck`、`wqb gate`、`wqb state` 直接改状态库。
3. **非补偿闸门**：失败项不靠其它高分补偿；PENDING/缺数据一律 `UNKNOWN`，不默认放行。
4. **确定性优先**：能用代码判定的（AST 自愈、MD5 防微调、Lesson 61 路由、文件锁）绝不交给 Token。
5. **零重度依赖**：Windows + Python 3.12 + SQLite（FTS5）；不上 Docker/Redis/PyTorch；所有 CLI 强制 UTF-8。

### 1.2 技能路由表（按触发条件选择，不按人名）
| 触发条件 | 加载技能 | 输入契约 | 退出条件 |
| :--- | :--- | :--- | :--- |
| 恢复会话 / 开工 / 冻结交接 | `wqb-orchestrator` | `CURRENT.json` + `snapshot.md` + SHA256 校验 | 快照校验通过并给出接续点 |
| 选数据集 / 字段核实 / 经济假说 | `wqb-research` | KB 摘要表（Top-7 + 3 探索）+ 字段五要素 | 假说 Spec（≤30 行）+ 证伪规则 |
| 起草 8 式批（模板≥5 + 原创≥3） | `wqb-generator` | 假说 Spec + `verified_skeletons.md` | 8 条表达式过 lint/dedup |
| 表达式落盘前 | `wqb-precheck` | `batch_draft.json` + `--channel` | exit 0（否则修结构，不微调） |
| 症状诊断 / 单变量手术 | `wqb-repair` | `diagnose` 输出 + `prescription_id` | `validate-opt` 通过（单轴改动） |
| PC 前 / PC 后稳健审计 | `wqb-robustness` | `end-gate` + `robust` 证据 | 八项审计带 `evidence_rows` |
| 出口把关 / 穷尽声明 | `wqb-skeptic-gate` | ≤8KB 任务包（不继承主会话） | `PROCEED/TEST_FIRST/HOLD` JSON 落盘 |
| 跨区/跨宇宙复制 | `wqb-migrate` | 已验证 alpha-id + targets | 合法迁移矩阵或语义缺口 |
| 收尾 / 证死 / 蒸馏 | `wqb-session-close` | 本役台账 + 3 败记录 | 补台账→证死→回写→`CURRENT.json`+SHA256 |

按需细则：`kb/rules/routing_and_genius.md`（赛道/Pyramid/Genius）、`expression_hygiene_and_tuning.md`
（写式/降 PC/调参）、`agent_discipline_and_aqp.md`（探针/止损/盲审/AQP）、`region_glb.md`（GLB）。

## 2. 阶段与不可跳闸门

### 2.1 单役主链（Station 1→4）
```
prepare-hypothesis/prepare-seeds → ingest-*        # Station 1：假说 + 证伪 + KB 引文
prepare-evolve/prepare-optimize  → ingest-*        # Station 2：规则 B 配对 + 3+1/6+2 手术
prepare-audit                   → ingest-audit     # Station 3：双面辩论 + 去冗余消融 → PENDING_REVIEW
prepare-distill                 → ingest-distill   # Station 4：DeltaGate 突破 → Playbook
```
统一用 `solve-task --task <path> --ingest` 执行 `auto_llm` / `agy`。状态机由 Python 独占驱动。

### 2.2 状态主干（单 trunk，不可回退）
`QUICK_CANDIDATE`（run-wave QUICK / QUICK_AMPLIFY）→ `PROMISING`（promote-quick + FULL 0-FAIL + dsr +
rank_score + family_id）→ `PENDING_REVIEW`（FinalAuditor + 消融）→ `APPROVED`（仅人工 `--i-authorize-submit`）。

### 2.3 不可跳闸门（缺一即停）
- **开工闸**：`wqb state restore` 必须 SHA256 匹配；不符 fail-closed，不按旧快照续跑。
- **预检闸**：`wqb precheck --draft <json> --channel RA|ATOM|PPA` 必须 exit 0。
- **回测闸**：`wqb sim` 前强制预检；批大小按 `core/batch_policy.py` 弹性窗口（单区 2–10；GLB 4–5）。
- **质量闸**：`wqb gate screen` 厂字形 + Failed RA 计数 → `prune` → `end-gate` → `selfcorr` →
  `prodcorr` → `wqb robust` 三件套；任一 `UNKNOWN` 即停，不用 `portfolio_score` 补偿。
- **出口闸**：`wqb-skeptic-gate` 裁决必须 `PASS`；含 `PENDING` 的假达标包一律 `REJECT`。

## 3. 质量通则

### 3.1 表达式卫生（`expression_gate.py` 硬拦截）
- 禁信号组合位常数权重（`0.5*a + 0.5*b`）→ 用 `add(a,b)` 或先 `rank` 再合成。
- 禁 `+0.001` 常数偏移救 NaN；禁裸 VECTOR（必须 `vec_avg`/`vec_sum`/`vec_stddev` 等包裹）。
- `group_backfill` 单式 ≤ 2；算子总出现 ≤ 20、不同算子 ≤ 12（`settings.yaml -> expression_gate` 为准）。
- 单批形态骨架 ≥ 2 种（探索批 `--require-diversity`）；修复/邻域批 `--allow-homogenous` 豁免。
- MD5 指纹查重指向 `.state/global_sim_fingerprints.sqlite`；仅改窗口/阈值（如 5→6）按伪变异整批打回。

### 3.2 换手 / Fitness / PC
- 降换手优先 `settings.decay`（目标 15–25%），不要在式内套 `ts_mean`；Turnover <12.5% 后再压无效。
- 慢信号 `LOW_2Y_SHARPE`：先 `maxTrade=OFF`（ASI 必须 ON）→ 再 decay/truncation → 最后换中性化。
- 降 PC 靠改持仓构成：`trade_when`/`if_else` 条件切换、60–90 天 `ts_delta`/`ts_returns` 换水平量、
  换中性化轴、`quantile(driver='gaussian')` 重排分布；**单改窗口无效**。

### 3.3 探针与止损（防漂移）
- 算子无安全/危险之分：不熟的先查 `data/operators_registry.json`，单腿探针确认量纲方向。
- 一批探针 `算子形态 N >= 3`；连续 3 批 `N = 1` → 强制换主算子族。
- 每 100–200 次模拟四选一：优化母本 / 跨轴迭代 / 升阶 / 斩线；禁“再看看”。
- Station 3 用 Zero-IS 盲审（先逻辑量纲、后 IS 数字），给 ≥2 条对立方风险 + 提交前去冗余消融。

## 4. 通道门槛（含 §0 三处冲突裁决）

### 4.1 算子上限按通道分流（裁决一）
- **PPA 槽**：强制 `genius_distinct_ops ≤ 8` 且 `fields ≤ 3`（平台原生限制）。
- **非 PPA 槽（RA/ATOM）**：`op_compressor.measure_expression_complexity` 校验
  `ppa_forced_route == False`，即 `unique_ops > 8` **或** `non_group_fields > 3`（总调用 ≤ 20）。
  常规 10–15 算子、4–6 字段；`ts_backfill`/`group_backfill` 免计唯一算子，六个分组字段
  （market/sector/industry/subindustry/country/exchange）不计字段数。
- 计数看**唯一算子**而非调用总次数；平台 `operatorCount` 是调用总次数，不能当唯一算子数。
- `inst_pnl()`/`convert()` 隐式引入 `pv1`，破坏 ATOM 资格；需 ATOM 时改用显式字段运算。

### 4.2 双标与 Pyramid
- `[Power Pool + ATOM]` 双标不占纯 PPA 每日 1 / 每月 10 提交限额；ATOM 免 IS-LADDER，
  低换手 (<30%) 阈值再打 0.85 折（`quick_mode.promote_ra_atom_limit_discount`）。
- Pyramid 桶 = `region × delay × category`；站满 3 个即换桶，同桶不堆到 6+；单 Alpha ≤2 数据类别；
  单数据集/单区域占比 ≤30%。

### 4.3 进程锁跨平台（裁决二）
- Windows 无 `fcntl`：共享鉴权锁用 `core/wqb_adapter.py:ProdCorrLock` 与 `core/sim_slot_semaphore.py`
  的 `msvcrt`/原子锁文件；绝不引入 `fcntl`。
- 3 小时共享 Session：`auth.create_session()` 带锁读写 `.state/.brain_session.json`（cookies +
  `expires_at` 3h）；遇 401 加锁刷新，遇 CAPTCHA 立即停机抛错。
- ProdCorr 单并发：锁文件 `.state/pc_rate_limit.lock`，300s 自旋；须先过 `pre_pc_end_gate` 且
  `localSC < 0.60`，未返回/为空一律未通过。

### 4.4 知识检索底座（裁决三）
- 坚持零 PyTorch：直接用 `core/kb_store.py` 的 SQLite FTS5（库路径 `knowledge/forum_fts5.sqlite`）。
- 检索策略对齐 AEGIS：`wqb kb search "<query>" --top 7 --explore 3`（30 篇候选池 → Top-7 核心 +
  3 篇随机探索），默认只打印单行摘要表，正文按帖号 `wqb kb read <item_id>` 定点读。

## 5. 地区附加线

### 5.1 GLB（唯一 COUNTRY 中性化、无 D0）
- 同时满足 AMER/APAC/EMEA 三分区 Sharpe ≥ 1（`LOW_GLB_*_SHARPE` checks）；
  1 个 GLB multi-sim 占 2 个并发槽，单批固定 4–5 条，禁 10 条打满。
- 中性化白名单见 `regions.GLB.allowed_neutralizations`；Theme 与 Pyramid 乘数叠加，选道先看 `radar`。

### 5.2 DEU / ATOM / ASI 备忘
- DEU `model` 域结论读 `knowledge/canonical/DEU_model.md`；已证死读
  `.agents/skills/wqb-repair/references/dead-paths.md`；有效骨架读 `knowledge/templates/verified_skeletons.md`。
- ATOM 单数据集免 IS-LADDER、天然高 Margin 低换手；`inst_pnl`/`convert` 会隐式破坏资格。
- ASI/MEA 迁移目标必须 `maxTrade=ON`；慢信号 `maxTrade=OFF` 豁免不适用 ASI。
- `portfolio_score.py` 已降级为 `alpha-index.tsv` 的 `rank_score` 辅助排序列，**不是准入门槛**。

## 6. 四层保存边界

| 层 | 内容 | 位置 | 规则 |
| :--- | :--- | :--- | :--- |
| L1 原始事实 | 回测原始 JSON、逐日 PnL | `campaigns/<id>/batches/`（gitignored） | 只落盘，不进对话 |
| L2 单行索引 | `alpha-index.tsv`、`batch_log.md`（每批 ≤3 行） | `campaigns/<id>/` | 对话只读索引行 |
| L3 快照/胶囊 | `CURRENT.json`（≤20KB + SHA256）、`context-capsule` | `campaigns/<id>/` / `.state/` | 压缩前冻结，按 hash+scope 复原，不符 fail-closed |
| L4 证死/模板 | 证死清单、Playbook、规则册 | `.agents/skills/*/references/`、`knowledge/`、`kb/rules/` | 记结论不记流水账 |

- `.state/` 与 `campaigns/*/batches/`、`pnl_store/` 由 `.gitignore` 排除，永不提交；
  `campaigns/.gitkeep` 保证新环境克隆后目录存在。
- `wqb state freeze-handoff` / `save-current` / `capsule-save|restore` 由 `state_gov.py` 管理；
  `do_not_reload` 清单内的内容压缩后不得复原。

## 7. 回报规范

- stdout 只输出紧凑结论/TSV；进度与诊断走 stderr；按 exit code 分支，不靠解析人读文本。
- 单批结束 stdout ≤ 15 行：批号、lint/dedup 结论、sim 模式、索引刷新行数、快照 SHA256 前 8 位。
- 汇报口径：已验证（PASS）/ 未验证（UNKNOWN + 原因）/ 已证死（附批次+日期+区域+失败归因）三段分开，
  不用“应该/大概”模糊 PENDING。
- 修改前披露：动手前用 ≤5 行说明复用的存量函数、新增/修改路径、行为差异；完成后只汇报验收结果与 diff 摘要。
- 绝不自动提交 Alpha；提交按钮仅在 `skeptic_verdict == PASS` 且人工点击后由 `alpha_submitter` 执行并回读确权。
