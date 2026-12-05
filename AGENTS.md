# WQB Alpha Harness — 全局宪法（AGENTS.md）

## 0. 操作员零废话开工协议（最高优先级）

- **先分类任务**：仅当用户明确要求**改代码 / 修 Bug / 补测试**时，才准读 `wqb_harness/` 与 `tests/` 下的 `.py`。
- **挖矿类指令**（“接着上次的跑”“挖 ASI 的 analyst”“跑某区某数据集”“继续上一役”）：
  **第 1 个工具调用必须是 `uv run wqb brief`**，用它的输出接续，不要先翻源码。
- **严禁**在挖矿任务中扫描或阅读：`wqb_harness/pipelines/`、`wqb_harness/core/`、
  `wqb_harness/tests/`、`docs/archive/`、`AUDIT_FIX_REVIEW_LINKS.md`。
- 需要某个命令的参数时，只准用 `uv run wqb <cmd> --help`，不要读实现代码。
- 目标是 30 秒内进入执行：`brief` → 按 §1.2 加载对应 SKILL → 直接推进。

> 唯一入口：`uv run wqb <subcommand>`（见 `wqb_harness/cli.py`）。宪法管底线、CLI 做统一出口；
> 所有数值阈值以 `wqb_harness/config/settings.yaml` 为唯一权威源；细则按需读 `wqb_harness/kb/rules/`。
> 本文件 ≤ 18,432 字节（防静默截断）；9 个 `.agents/skills/<name>/SKILL.md` 各 ≤ 100 行。
> 硬红线：**永不自动提交 Alpha**——Web 人工确认台是唯一提交出口（`--i-authorize-submit`）。

### 0.1 全自主执行与四条刚性停机条件
仅允许在 4 种条件下停机交卷：① 候选通过 `wqb review` 五维全绿（停在 Web 确认台待人工拍板）；② 存在 `.state/STOP` 或用户喊停；③ 账号认证/CAPTCHA 级真实阻塞；④ 触发 `TRACK_BUDGET_EXHAUSTED`（CLI 退出码 42）。
**明令禁止**在挖矿中途停下来向用户出选择题（如"选 1 还是 2 / 是否继续"）；只要 `wqb review` 返回 `next_cmd` 就自主推进到底。

### 1.3 多赛道并行派发协议（对齐外环边界）
用户一次下发 `>= 2` 条赛道时，主会话切换为顶层调度者：为每条赛道各自初始化独立 `campaigns/<track_id>/` 与**独立 `budget.max_legs`**（不再均分切碎单赛道预算），并行派生独立子代理各自跑完单赛道内环闭环；主会话禁止亲自调 `wqb sim`，只汇总各赛道最终结果表。单赛道直接续跑原 campaign。

**矿工职责边界（Stage 3 固化）**：矿工在自己的 `--campaign` 内跑完 `查库→探针→探索→diagnose→repair→upgrade-full→end-gate→本地 SelfCorr→robust` 即交卷；**不抢 300s ProdCorr 锁**（`gate prodcorr --live --lock-timeout 60`，超时 exit `75` `PRODCORR_LOCK_BUSY` 立即交还槽位），**不写全局知识库**。跨支线聚类去重、串行 `prodcorr`、黑盒 `wqb skeptic`、串行知识回写，全部由顶层主控收尾时执行。

**KB 并发边界**：并行子代理可并发**只读** Layer 1 与 Layer 2（`wqb kb search` / `wqb kb get` / `wqb kb read`，依托 SQLite WAL 并发读）；**严禁**在并行子代理内执行 `wqb kb sync` 或并发改写共享 Layer 1 文件。`wqb state kb-append` 等知识回写统一由顶层主控在汇总收尾时**串行**执行。对抗盲审由 Python 进程内部黑盒执行（`uv run wqb skeptic`）：`pack_from_disk` 只出 `audits/skeptic_pack_<ID>.json`（`<= 8KB`，零 IS 数字），确定性核验走独立的 `audits/skeptic_evidence_<ID>.json`（不发给 LLM），裁决由 `write_signed_audit` 落盘。

## 1. 不变量与技能路由

### 1.1 五条不变量（每步都必须成立）
1. **事实落盘、索引进会话**：原始回测 JSON 只写 `campaigns/<id>/batches/`；对话里只读
   `campaigns/<id>/alpha-index.tsv` 单行索引与 `campaigns/<id>/CURRENT.json` 快照（≤20KB + SHA256），
   绝不把大 JSON / 逐日 PnL 读进上下文。
2. **唯一控制平面**：AI 只在 `uv run wqb` 子命令内行动；不手写未封印任务包，
   不绕过 `wqb precheck`、`wqb gate`、`wqb state` 直接改状态库。
3. **非补偿闸门**：失败项不靠其它高分补偿；PENDING/缺数据一律 `UNKNOWN`，不默认放行。
4. **确定性优先**：能用代码判定的（AST 自愈、MD5 防微调、PPA 分流判定、文件锁）绝不交给 Token。
5. **零重度依赖**：Windows + Python 3.12 + SQLite（FTS5）；不上 Docker/Redis/PyTorch；所有 CLI 强制 UTF-8。

### 1.2 技能路由表（按触发条件选择，不按人名）
| 触发条件 | 加载技能 | 输入契约 | 退出条件 |
| :--- | :--- | :--- | :--- |
| 恢复会话 / 开工 / 冻结交接 | `wqb-orchestrator` | `campaigns/<id>/CURRENT.json` + SHA256 校验 | 快照校验通过并给出接续点 |
| 选数据集 / 字段核实 / 经济假说 | `wqb-research` | KB 摘要表（Top-7 + 3 探索）+ 字段五要素 | 假说 Spec（≤30 行）+ 证伪规则 |
| 起草 8 式批（模板≤4/AST 实测≤50% + 原创/空桶≥4） | `wqb-generator` | 假说 Spec + `knowledge/templates/verified_skeletons.md` | 8 条表达式过 lint/dedup + AST 多样性门 |
| 表达式落盘前 | `wqb-precheck` | `batch_draft.json` + `--channel` | exit 0（否则修结构，不微调） |
| 症状诊断 / 单变量手术 | `wqb-repair` | `wqb gate screen/end-gate --campaign` 输出 + `prescription_id` | 单轴 diff 复核 + `wqb precheck --mode repair` 通过 |
| PC 前 / PC 后稳健审计 | `wqb-robustness` | `end-gate` + `robust` 证据 | 八项审计带 `evidence_rows` |
| 出口把关 / 穷尽声明 | `wqb-skeptic-gate` | ≤8KB 只读任务包（独立子代理） | `PROCEED` JSON 落盘且哈希自洽 |
| 跨区/跨宇宙复制 | `wqb-migrate` | 已验证 alpha-id + targets | 合法迁移矩阵或语义缺口 |
| 收尾 / 证死 / 蒸馏 | `wqb-session-close` | 本役台账 + 3 败记录 | 补台账→证死→回写→`CURRENT.json`+SHA256 |

按需细则：`wqb_harness/kb/rules/routing_and_genius.md`（赛道/Pyramid/Genius）、
`wqb_harness/kb/rules/expression_hygiene_and_tuning.md`（写式/降 PC/调参）、
`wqb_harness/kb/rules/agent_discipline_and_aqp.md`（探针/止损/盲审/AQP）、
`wqb_harness/kb/rules/region_glb.md`（GLB）。

## 2. 阶段与不可跳闸门

### 2.1 工序技能链（9 个正交 Skill）
单役按工序依次加载 `.agents/skills/<name>/SKILL.md`（详见 §1.2 技能路由表）：
`wqb-orchestrator`（开工）→ `wqb-research`（选数据集）→ `wqb-generator`（起草 8 式）→
`wqb-precheck`（预检）→ **`wqb sim`**（回测）→ `wqb-repair`（症状手术）/ `wqb-robustness`（稳健闸）→
`wqb-skeptic-gate`（出口裁决）→ `wqb-migrate`（跨区放大）/ `wqb-session-close`（收尾固化）。

### 2.2 状态主干（单 trunk，不可回退）
`DRAFT` → `PRECHECKED` → `QUICK_SIMULATED` →（`wqb sim --upgrade-full <id>`）→
`SIMULATED(FULL)` → `SCREENED`（EndGate + LocalSC）→ `PC_PASSED` →
`ROBUST_PASSED` → `SKEPTIC_APPROVED` → `HUMAN_SUBMITTED`。
每级只前进；任一闸门 `UNKNOWN`/`REJECT` 即停，不允许跨级或回退。
**QUICK→FULL 升阶**是唯一合法的"同式重跑"：指纹表记录 `sim_mode`，FULL 可覆盖
同一 MD5 的 QUICK 记录一次，第二次 FULL 才判重。

### 2.3 不可跳闸门（缺一即停）
- **开工闸**：`uv run wqb state check-constitution` + `campaigns/<id>/CURRENT.json` SHA256 校验；不符 fail-closed，不按旧快照续跑。
- **预检闸**：`uv run wqb precheck --draft <json> --channel RA|ATOM|PPA` 必须 exit 0；双标场景可加 `--allow-ppa-dual`。
- **回测闸**：`uv run wqb sim` 前强制预检；批大小按 `wqb_harness/core/batch_policy.py` 弹性窗口（单区 2–10；GLB 4–5）。
- **质量闸**：`uv run wqb gate screen --channel RA|ATOM|PPA` → `prune` → `end-gate` → `selfcorr` →
  `prodcorr` → `uv run wqb robust` 三件套；任一 `UNKNOWN` 即停，不用打分补偿。
- **出口闸**：`wqb-skeptic-gate` 裁决必须为 `PROCEED`；含 `PENDING` 的假达标包一律 `REJECT`。
- **提交闸**：仅 Web 人工确认台点击后由 `alpha_submitter` 执行并回读确权。

## 3. 质量通则

### 3.1 表达式卫生（`wqb_harness/core/expression_gate.py` 硬拦截）
- 禁信号组合位常数权重（`0.5*a + 0.5*b`）→ 用 `add(a,b)` 或先 `rank` 再合成。
- 禁 `+0.001` 常数偏移救 NaN；禁裸 VECTOR（必须 `vec_avg`/`vec_sum`/`vec_stddev` 等包裹）。
- `group_backfill` 单式 ≤ 2；算子总出现 ≤ 24、不同算子 ≤ 16（以
  `wqb_harness/config/settings.yaml -> expression_gate` 为准；早/中阶优化梯度仍按
  `anti_overfit_and_dedup.max_operator_count_early|optimize`）。
- 探索批不同骨架 ≥4 种、同字段同骨架仅换窗口 ≤2 条（`--mode explore`）；修复批用 `--mode repair`。
- MD5 指纹查重指向 `.state/global_sim_fingerprints.sqlite`；仅改窗口/阈值（如 5→6）按伪变异整批打回。

### 3.2 换手 / Fitness / PC
- 降换手优先 `settings.decay`（目标 15–25%），不要在式内套 `ts_mean`；Turnover <12.5% 后再压无效。
- 慢信号 `LOW_2Y_SHARPE`：先 `maxTrade=OFF`（ASI 必须 ON）→ 再 decay/truncation → 最后换中性化。
- 降 PC 靠改持仓构成：`trade_when`/`if_else` 条件切换、60–90 天 `ts_delta`/`ts_returns` 换水平量、
  换中性化轴、`quantile(driver='gaussian')` 重排分布；**单改窗口无效**。

### 3.3 探针与止损（防漂移）
- 算子无安全/危险之分：不熟的先查 `wqb_harness/data/operators_registry.json`，单腿探针确认量纲方向。
- 一批探针 `算子形态 N >= 3`；连续 3 批 `N = 1` → 强制换主算子族。
- 每 100–200 次模拟四选一：优化母本 / 跨轴迭代 / 升阶 / 斩线；禁“再看看”。
- 提交前用 Zero-IS 盲审（先逻辑量纲、后 IS 数字），给 ≥2 条对立方风险 + 去冗余消融。

## 4. 通道门槛

### 4.1 算子上限按通道分流（**分两期**）
**搜索期（`explore`/`diagnose`/`repair`/`robust`/`probe`）**：Lesson 61 只打路由标签
`route_hint="PPA_NATIVE_SHAPE"`，**绝不阻断回测**。1~2 字段裸探针与
`verified_skeletons.md` 全部定版骨架在 RA/ATOM 搜索中一律合法——绝不为了躲
强制分流去硬拼垃圾字段（这会直接毁掉归因）。
**提交期（`preflight_check_alpha`）**：路由在此一次性裁决。仅当目标为纯 RA 且
当日/当月纯 PPA 额度已满（或未勾选允许 PPA 路由）时，才拦截
`ppa_forced_route == True` 的候选，并提示改用正交双腿扩宽或走 PPA 通道。
- **PPA 槽**：始终强制 `genius_distinct_ops ≤ 8` 且 `fields ≤ 3`（平台硬限制）。
- **非 PPA 槽（RA/ATOM）**：`wqb_harness/core/op_compressor.py:measure_expression_complexity`
  的 `ppa_forced_route == False`（即 `unique_ops > 8` **或** `non_group_fields > 3`）
  仅在**提交期**作为准入条件（总调用 ≤ 24；常规 10–16 算子、4–6 字段）。
  `ts_backfill`/`group_backfill` 免计唯一算子，六个分组字段
  （market/sector/industry/subindustry/country/exchange）不计字段数。
- **双标豁免**：`[Power Pool + ATOM]` 单字段 Pure ATOM 可用 `--allow-ppa-dual` 显式豁免强制分流；
  `delay==0` 天然豁免。避免为躲分流硬堆 9+ 算子导致过拟合。
- 计数看**唯一算子**而非调用总次数；平台 `operatorCount` 是调用总次数，不能当唯一算子数。
- `inst_pnl()`/`convert()` 隐式引入 `pv1`，破坏 ATOM 资格；需 ATOM 时改用显式字段运算。

### 4.2 核心指标速查表（严格取自 `wqb_harness/config/settings.yaml`）
| 指标 | RA（D1 / D0） | ATOM（单数据集） | PPA | 配置键 |
| :--- | :--- | :--- | :--- | :--- |
| Sharpe | 1.25 / 1.55 | 同 RA 基线；失败项 limit ×0.68 | 1.15 | `quick_mode.promote_ra_min_sharpe` / `promote_d0_ra_min_sharpe` / `promote_ppa_min_sharpe` / `promote_ra_atom_limit_discount` |
| 2Y Sharpe | 0.50（严格） | 0.50（严格，不随 IS Ladder 豁免） | 0.50 | `quick_mode.promote_min_2y_sharpe` |
| Fitness | 0.75 / 1.00 | 同 RA 基线；失败项 limit ×0.68 | 0.60 | `quick_mode.promote_ra_min_fitness` / `promote_d0_ra_min_fitness` / `promote_ppa_min_fitness` |
| Turnover | 软上限 0.40 / 提示 0.20 | 同 RA | 同 RA | `anti_overfit_and_dedup.max_turnover` / `soft_turnover_hint`（硬拦截走官方 HIGH_TURNOVER） |
| Margin bps | USA/EUR 10；GBR/DEU/ASI/GLB 15；IND/MEA 20 | 同区域底线 | `max(5, 区域底线×0.5)` | `regions.<R>.margin_min_bps`；`pipelines/quick_promoter.py` |
| PC | 理想 0.55 / 可接受 0.60 / 硬 0.70 | 同 RA | **< 0.50（PPAC, `ppac_hard_max`）** | `family_strategy.pc_ideal_max|pc_acceptable_max|pc_hard_max` / `ppac_hard_max` |
| SC | 硬 0.50（严格 0.45） | 同 RA | 同 RA | `family_strategy.self_corr_hard_max|self_corr_strict_max` |

> ATOM 免普通 `IS_LADDER_SHARPE`，但 `LOW_2Y_SHARPE` 始终严格；PPA 不套用 RA 的 `SUBMISSION_LIMIT`（独立配额）。
> 通道专属 Failed 判定见 `wqb_harness/config/settings.yaml -> channel_check_policy` 与 `wqb_harness/quality_gate.py:screen`。

### 4.3 双标与 Pyramid
- `[Power Pool + ATOM]` 双标不占纯 PPA 每日 1 / 每月 10 提交限额；ATOM 免 IS-LADDER，
  低换手 (<30%) 阈值再打 0.85 折（`quick_mode.promote_ra_atom_limit_discount`）。
- Pyramid 桶 = `region × delay × category`；站满 3 个即换桶，同桶不堆到 6+；单 Alpha ≤2 数据类别；
  单数据集/单区域占比 ≤30%。

### 4.4 进程锁跨平台
- Windows 无 `fcntl`：共享鉴权锁用 `wqb_harness/core/wqb_adapter.py:ProdCorrLock` 与
  `wqb_harness/core/sim_slot_semaphore.py` 的 `msvcrt`/原子锁文件；绝不引入 `fcntl`。
- 3 小时共享 Session：`auth.create_session()` 带锁读写 `.state/.brain_session.json`（cookies +
  `expires_at` 3h）；遇 401 加锁刷新，遇 CAPTCHA 立即停机抛错。
- ProdCorr 单并发：锁文件 `.state/pc_rate_limit.lock`，300s 自旋；须先过 `pre_pc_end_gate` 且
  `localSC <= 0.50`，未返回/为空一律未通过。

### 4.5 知识检索底座
- 坚持零 PyTorch：直接用 `wqb_harness/core/kb_store.py` 的 SQLite FTS5
  （索引路径见 `wqb_harness/config/settings.yaml -> knowledge_base.fts_index_path`）。
- 检索策略对齐 AEGIS：`wqb kb search "<query>" --top 7 --explore 3`（30 篇候选池 → Top-7 核心 +
  3 篇随机探索），默认只打印单行摘要表，正文按帖号 `wqb kb get <item_id> --lines 1:80` 定点读。

## 5. 地区附加线

### 5.1 GLB（唯一 COUNTRY 中性化、无 D0）
- 同时满足 AMER/APAC/EMEA 三分区 Sharpe ≥ 1（`LOW_GLB_*_SHARPE` checks）；
  1 个 GLB multi-sim 占 2 个并发槽，单批固定 4–5 条，禁 10 条打满。
- 中性化白名单见 `wqb_harness/config/settings.yaml -> regions.GLB.allowed_neutralizations`；
  Theme 与 Pyramid 乘数叠加，选道先看 `radar`。

### 5.2 DEU / ATOM / ASI 备忘
- 区域/赛道结论读 `knowledge/canonical/` 下对应文档；已证死读
  `.agents/skills/wqb-repair/references/dead-paths.md`；有效骨架读 `knowledge/templates/verified_skeletons.md`。
- ATOM 单数据集免 IS-LADDER、天然高 Margin 低换手；`inst_pnl`/`convert` 会隐式破坏资格。
- ASI/MEA 迁移目标必须 `maxTrade=ON`；慢信号 `maxTrade=OFF` 豁免不适用 ASI。
- `wqb_harness/core/portfolio_score.py` 仅作 `campaigns/<id>/alpha-index.tsv` 的 `rank_score`
  辅助排序列，**不是准入门槛**。

## 6. 四层保存边界

| 层 | 内容 | 位置 | 规则 |
| :--- | :--- | :--- | :--- |
| L1 原始事实 | 回测原始 JSON、逐日 PnL | `campaigns/<id>/batches/`（gitignored） | 只落盘，不进对话 |
| L2 单行索引 | `alpha-index.tsv`、`batch_log.md`（每批 ≤3 行） | `campaigns/<id>/` | 对话只读索引行 |
| L3 快照/胶囊 | `CURRENT.json`（≤20KB + SHA256）、`context-capsule` | `campaigns/<id>/` / `.state/` | 压缩前冻结，按 hash+scope 复原，不符 fail-closed |
| L4 证死/模板 | 证死清单、Playbook、规则册 | `.agents/skills/*/references/`、`knowledge/`、`wqb_harness/kb/rules/` | 记结论不记流水账 |

- `.state/` 与 `campaigns/*/batches/`、`pnl_store/` 由 `.gitignore` 排除，永不提交；
  `campaigns/.gitkeep` 保证新环境克隆后目录存在。
- `wqb state freeze-handoff` / `save-current` / `capsule-save|restore` 由
  `wqb_harness/state_gov.py` 管理；`do_not_reload` 清单内的内容压缩后不得复原。

## 7. 守护进程与信号文件
- 唯一入口 `start_daemon.bat` → `uv run wqb daemon --dry-run`（3+1 槽位 dry-run 规划器，从不提交 Alpha）。
- 熔断：仓库根 `.state/STOP`（存在即退出循环）；暂停：仓库根 `.state/PAUSE`（存在即跳过本轮，不退出）。
- `wqb_harness/pipelines/harness_cli.py` 的旧 `daemon` / job_queue 队列不在入口路径中使用，仅作历史兼容保留。

## 8. 回报规范

- stdout 只输出紧凑结论/TSV；进度与诊断走 stderr；按 exit code 分支，不靠解析人读文本。
- stdout/stderr 均已 `line_buffering=True`，接管道也能实时逐行看到进度；但**不要**把 `wqb`
  接到会吞掉退出码的管道（如 PowerShell `Select-Object -Last N`，或 `cmd | findstr`），
  否则失败会被当成成功。要看尾部就重定向到文件再读：`wqb ... > out.txt 2>&1`。
- 单批结束 stdout ≤ 15 行：批号、lint/dedup 结论、sim 模式、索引刷新行数、快照 SHA256 前 8 位。
- 汇报口径：已验证（PASS）/ 未验证（UNKNOWN + 原因）/ 已证死（附批次+日期+区域+失败归因）三段分开，
  不用“应该/大概”模糊 PENDING。
- 修改前披露：动手前用 ≤5 行说明复用的存量函数、新增/修改路径、行为差异；完成后只汇报验收结果与 diff 摘要。
- 绝不自动提交 Alpha；提交按钮仅在 `skeptic_verdict == PASS` 且人工点击后由 `alpha_submitter` 执行并回读确权。
