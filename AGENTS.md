# WQB Alpha Harness — 全局宪法（AGENTS.md）

## 0. 操作员零废话开工协议（最高优先级）

- **先分类任务**：仅当用户明确要求**改代码 / 修 Bug / 补测试**时，才准读 `wqb_harness/` 与 `tests/` 下的 `.py`。
- **挖矿类指令**（“接着上次的跑”“挖 ASI 的 analyst”“跑某区某数据集”“继续上一役”）：
  **第 1 个工具调用必须是 `uv run wqb brief`**，用它的输出接续，不要先翻源码。
- **严禁**在挖矿任务中扫描或阅读：`pipelines/`、`core/`、`tests/`、`docs/archive/`。
- 需要某个命令的参数时，只准用 `uv run wqb <cmd> --help`，不要读实现代码。
- 目标是 30 秒内进入执行：`brief` → 按 §1.2 加载对应 SKILL → 直接推进。

> 唯一入口：`uv run wqb <subcommand>`（见 `wqb_harness/cli.py`）。宪法管底线、CLI 做统一出口；
> 所有数值阈值以 `wqb_harness/config/settings.yaml` 为唯一权威源；细则按需读 `kb/rules/`。
> 本文件 ≤ 18,432 字节；9 个 `.agents/skills/<name>/SKILL.md` 各 ≤ 100 行。
> 硬红线：**永不自动提交 Alpha**——Web 人工确认台是唯一提交出口（`--i-authorize-submit`）。

### 0.1 全自主执行与四条刚性停机条件
仅 4 种可停机交卷：① `wqb review` 五维全绿（停 Web 确认台待人工拍板）；② 存在 `.state/STOP` 或用户喊停；
③ 账号认证/CAPTCHA 级真实阻塞；④ `TRACK_BUDGET_EXHAUSTED`（exit 42）。**禁止**中途向用户出选择题；
`wqb review` 有 `next_cmd` 就自主推进到底。

### 1.3 多赛道并行派发协议（对齐外环边界）
用户一次下发 `>= 2` 条赛道时，主会话切换为顶层调度者：每条赛道各自初始化独立 `campaigns/<track_id>/`
与**独立 `budget.max_legs`**（不再均分），并行派生子代理各跑完单赛道内环闭环；主会话禁止亲自调
`wqb sim`，只汇总各赛道结果表。单赛道直接续跑原 campaign。

**矿工边界**：在自己的 `--campaign` 内跑完 `探索→diagnose→repair→upgrade-full→end-gate→本地SelfCorr→robust` 即交卷；**不抢 300s ProdCorr 锁**（超时 exit `75` 立即交还），**不写全局知识库**。聚类去重、串行 `prodcorr`、黑盒 `wqb skeptic`、知识回写由主控收尾。

**KB 边界**：`kb search/get/read` 可并发只读；**严禁**子代理内 `wqb kb sync` 或改写 Layer 1。盲审在 Python 进程内黑盒执行：`audits/skeptic_pack_<ID>.json`（`<=8KB`，零 IS 数字）发 LLM，`audits/skeptic_evidence_<ID>.json`（HMAC，含 checks/年表/相关系数）只给 `validate_verdict`；裁决由 `write_signed_audit` 签名，`verify-skeptic` 手工注入仅在 `WQB_ALLOW_OFFLINE_SKEPTIC_MOCK=1` 下可用。

## 1. 不变量与技能路由

### 1.1 五条不变量（每步都必须成立）
1. **事实落盘、索引进会话**：原始 JSON 只写 `campaigns/<id>/batches/`；对话只读 `alpha-index.tsv`
   与 `CURRENT.json`（≤20KB + SHA256），绝不把大 JSON / 逐日 PnL 读进上下文。
2. **唯一控制平面**：AI 只在 `uv run wqb` 子命令内行动；不手写未封印任务包，
   不绕过 `wqb precheck`、`wqb gate`、`wqb state` 直接改状态库。
3. **非补偿闸门**：失败项不靠其它高分补偿；PENDING/缺数据一律 `UNKNOWN`，不默认放行。
4. **确定性优先**：能用代码判定的（AST 自愈、MD5 防微调、PPA 分流判定、文件锁）绝不交给 Token。
5. **零重度依赖**：Windows + Python 3.12 + SQLite（FTS5）；不上 Docker/Redis/PyTorch；所有 CLI 强制 UTF-8。

### 1.2 技能路由表（按触发条件选择，不按人名）
| 触发条件 | 加载技能 | 输入契约 | 退出条件 |
| :--- | :--- | :--- | :--- |
| 恢复会话 / 开工 / 冻结交接 | `wqb-orchestrator` | `CURRENT.json` + SHA256 校验 | 快照校验通过并给出接续点 |
| 选数据集 / 字段核实 / 经济假说 | `wqb-research` | KB 摘要表（Top-7+3）+ 字段五要素 | 假说 Spec（≤30 行）+ 证伪规则 |
| 起草 8 式批（模板≤4/AST≤50% + 原创/空桶≥4） | `wqb-generator` | 假说 Spec + `verified_skeletons.md` | 8 式过 lint/dedup + 多样性门 |
| 表达式落盘前 | `wqb-precheck` | `batch_draft.json` + `--channel` | exit 0（否则修结构，不微调） |
| 症状诊断 / 单变量手术 | `wqb-repair` | `gate screen/end-gate --campaign` 输出 + `prescription_id` | 单轴 diff 复核 + `precheck --mode repair` 通过 |
| PC 前 / PC 后稳健审计 | `wqb-robustness` | `end-gate` + `robust` 证据 | 八项审计带 `evidence_rows` |
| 出口把关 / 穷尽声明 | `wqb-skeptic-gate` | ≤8KB 只读任务包 | `PROCEED` JSON 落盘且哈希自洽 |
| 跨区/跨宇宙复制 | `wqb-migrate` | 已验证 alpha-id + targets | 合法迁移矩阵或语义缺口 |
| 收尾 / 证死 / 蒸馏 | `wqb-session-close` | 本役台账 + 3 败记录 | 补台账→证死→回写→快照+SHA256 |

按需细则：`kb/rules/` 下 `routing_and_genius`（赛道/Pyramid/Genius）、`expression_hygiene_and_tuning`
（写式/降 PC/调参/**6 主题族表**）、`agent_discipline_and_aqp`（探针/止损/盲审/AQP）、`region_glb`（GLB）、
`batch_diversity_gates`（多样性六族）。

## 2. 阶段与不可跳闸门

### 2.1 工序技能链（9 个正交 Skill）
按工序加载 `.agents/skills/wqb-<name>/SKILL.md`（路由见 §1.2）：`orchestrator`→`research`→`generator`→
`precheck`→**`sim`**→`repair`/`robustness`→`skeptic-gate`→`migrate`/`session-close`。

### 2.2 状态主干（单 trunk，不可回退）
`DRAFT` → `PRECHECKED` → `QUICK_SIMULATED` →（`wqb sim --upgrade-full <id>`）→ `SIMULATED(FULL)` →
`SCREENED`（EndGate + LocalSC）→ `PC_PASSED` → `ROBUST_PASSED` → `SKEPTIC_APPROVED` → `HUMAN_SUBMITTED`。
每级只前进；任一闸门 `UNKNOWN`/`REJECT` 即停，不允许跨级或回退。**QUICK→FULL 升阶**是唯一合法的
"同式重跑"：指纹表记录 `sim_mode`，FULL 可覆盖同一 MD5 的 QUICK 记录一次，第二次 FULL 才判重。

### 2.3 不可跳闸门（缺一即停）
- **开工闸**：`state check-constitution` + `CURRENT.json` SHA256 校验；不符 fail-closed，不按旧快照续跑。
- **预检闸**：`precheck --draft <json> --channel …` 必须 exit 0；双标场景可加 `--allow-ppa-dual`。
- **回测闸**：`sim` 前强制预检；批大小按 `core/batch_policy.py`（单区 2–10；GLB 4–5）。
- **质量闸**：`gate screen` → `prune` → `end-gate` → `selfcorr` → `prodcorr` → `robust`；任一 `UNKNOWN` 即停。
- **出口闸**：`wqb-skeptic-gate` 裁决必须为 `PROCEED`；含 `PENDING` 的假达标包一律 `REJECT`。
- **提交闸**：仅 Web 人工确认台点击后由 `alpha_submitter` 执行并回读确权。

### 2.4 五档流转状态机（`core/gates.py:classify_next_round_action`，唯一口径）
一条结果只落**第一个**命中的档，高档指标永不为低档开脱：

| 档 | 判定（D1；D0 括号内） | 允许的下一步 |
| :--- | :--- | :--- |
| `DROP_HARD` | 厂字平尾 / 死因子 / `UNITS` / 换手<1% / 集中度>50% | 直接淘汰，写 `failure_reason` |
| `DROP_WEAK` | `|Sharpe|<0.60`（D0 <0.90） | 淘汰；**仅当 ≥4 个算子族全弱**才计入字段证死，1–2 族禁止判死 |
| `NEXT_ROUND_DIAGNOSE` | `0.60≤|Sharpe|<0.80` 或 `Sharpe≤-0.80`（D0 0.90–1.15） | 单变量遍历（Universe→中性化→Decay），≤6 腿；强负值标 `FLIP_CANDIDATE` 进 `reverse()` |
| `NEXT_ROUND_REPAIR` | `Sharpe≥0.80` 且 `Fitness≥0.45`，未达晋级线 | 入下轮前先按 `|corr|≤0.50` 粗聚类去重；`--mode repair`，≤3 轮 / ≤8 腿，每阶须净提升 |
| `PROMOTE_FULL` | 达 §4.2 晋级线（Sharpe 容差 −0.05） | 动 `audit_reserve` 跑 `wqb sim --upgrade-full` |

结果写进 `alpha-index.tsv -> next_action` 并在 `wqb brief` 汇总；分歧只准在此函数内改。

## 3. 质量通则

### 3.1 表达式卫生（`core/expression_gate.py` 硬拦截）
- 禁常数权重合成（`0.5*a + 0.5*b`）→ 用 `add(a,b)` 或先 `rank` 再合成；禁 `+0.001` 救 NaN；禁裸 VECTOR。
- `group_backfill` 单式 ≤ 2；算子总出现 ≤ 24、不同 ≤ 16（以 `settings.yaml -> expression_gate` 为准）。
- 探索批不同骨架 ≥4、同骨架仅换窗口 ≤2 条（`--mode explore`）；修复批用 `--mode repair`。
- MD5 查重指向 `.state/global_sim_fingerprints.sqlite`；仅改窗口/阈值按伪变异打回。

### 3.2 换手 / Fitness / PC / 探针
- 降换手优先 `settings.decay`（目标 15–25%），不要在式内套 `ts_mean`；Turnover <12.5% 后再压无效。
- 慢信号 `LOW_2Y_SHARPE`：先 `maxTrade=OFF`（ASI 必须 ON）→ 再 decay/truncation → 最后换中性化。
- 降 PC 靠改持仓构成：`trade_when`/`if_else` 条件切换、60–90 天 `ts_delta`/`ts_returns` 换水平量、
  换中性化轴、`quantile(driver='gaussian')` 重排分布；**单改窗口无效**（分区弹药库见 `wqb-repair/references/`）。
- 算子无安全/危险之分：不熟的先查 `data/operators_registry.json`，单腿探针确认量纲方向。
- 一批探针 `算子形态 N >= 3`；连续 3 批 `N = 1` → 强制换主算子族。
- 每 100–200 次模拟四选一：优化母本 / 跨轴迭代 / 升阶 / 斩线；禁"再看看"。
- 提交前 Zero-IS 盲审（先逻辑量纲、后 IS 数字），给 ≥2 条对立方风险 + 去冗余消融。

## 4. 通道门槛

### 4.1 算子上限按通道分流（**分两期**）
**搜索期**（`explore`/`diagnose`/`repair`/`robust`/`probe`）：Lesson 61 只打标签
`route_hint="PPA_NATIVE_SHAPE"`，**绝不阻断回测**；裸探针与定版骨架在搜索中一律合法，绝不硬拼
垃圾字段躲分流（归因会被毁掉）。**提交期**（`preflight_check_alpha`）：仅当纯 RA 且 PPA 额度已满
（或未勾 `--allow-ppa-dual`）时拦截 `ppa_forced_route`，提示正交双腿扩宽或走 PPA。
- **PPA 槽**：始终 `genius_distinct_ops ≤ 8` 且 `fields ≤ 3`（平台硬限制）；非 PPA 槽的
  `unique_ops > 8` / `non_group_fields > 3` 仅作**提交期**准入（总调用 ≤ 24）。`ts_backfill`/
  `group_backfill` 免计唯一算子，6 个分组字段不计字段数。
- **双标豁免**：`[Power Pool + ATOM]` 单字段可用 `--allow-ppa-dual`；`delay==0` 天然豁免。
- 计数看**唯一算子**；平台 `operatorCount` 是调用总数。
- `inst_pnl()`/`convert()` 隐式引入 `pv1`，破坏 ATOM 资格；需 ATOM 时改显式字段运算。

### 4.2 核心指标速查表（取自 `config/settings.yaml`）
| 指标 | RA（D1 / D0） | ATOM | PPA | 配置键（前缀 `quick_mode.`/`family_strategy.` 省略） |
| :--- | :--- | :--- | :--- | :--- |
| Sharpe | 1.25 / 1.55 | 同 RA；失败项 limit ×0.68 | 1.15 | `promote_ra_min_sharpe` / `promote_d0_ra_min_sharpe` / `promote_ppa_min_sharpe` / `promote_ra_atom_limit_discount` |
| 2Y Sharpe | 0.50（严格） | 0.50（严格） | 0.50 | `promote_min_2y_sharpe` |
| Fitness | 0.75 / 1.00 | 同 RA；失败项 limit ×0.68 | 0.60 | `promote_ra_min_fitness` / `promote_d0_ra_min_fitness` / `promote_ppa_min_fitness` |
| Turnover | 软上限 0.40 / 提示 0.20 | 同 RA | 同 RA | `anti_overfit_and_dedup.max_turnover` |
| Margin bps | USA 8；EUR 10；GBR/DEU/ASI/GLB 15；IND/MEA 20 | 同区域 | `max(5, 底线×0.5)`（**只决定挂不挂 PowerPoolSelected**，不判死） | `regions.<R>.margin_min_bps`；`core/gates.py:_region_margin_floors` |
| PC | 理想 0.55 / 可接受 0.60 / 硬 0.70 | 同 RA | **< 0.50（PPAC）** | `pc_ideal_max|pc_acceptable_max|pc_hard_max` / `ppac_hard_max` |
| SC | 硬 0.50（严格 0.45） | 同 RA | 同 RA | `self_corr_hard_max|self_corr_strict_max` |

> ATOM 免 `IS_LADDER_SHARPE`，但 `LOW_2Y_SHARPE` 始终严格；PPA 不套 RA 的 `SUBMISSION_LIMIT`。
> 通道 Failed 口径见 `settings.yaml -> channel_check_policy` 与 `quality_gate.py:screen`。**QUICK 只判结构性
> 硬伤**（`UNITS`/`CONCENTRATED_WEIGHT`/`LOW_TURNOVER`）；平台按 RA 标准打的 `LOW_SHARPE` 只决定
> `next_action`（§2.4），不判死。

### 4.3 双标与 Pyramid
- `[Power Pool + ATOM]` 双标不占纯 PPA 每日 1 / 每月 10 提交限额；ATOM 免 IS-LADDER。
- Pyramid 桶 = `region × delay × category`；站满 3 个即换桶，同桶不堆到 6+；单 Alpha ≤2 数据类别；
  单数据集/单区域占比 ≤30%。

### 4.4 进程锁与知识检索
- Windows 无 `fcntl`：鉴权锁用 `core/wqb_adapter.py:ProdCorrLock` 与 `core/sim_slot_semaphore.py` 的
  `msvcrt`/原子锁文件。3 小时 Session 由 `auth.create_session()` 带锁读写 `.state/.brain_session.json`；
  遇 401 加锁刷新，遇 CAPTCHA 立即停机。
- ProdCorr 单并发：`.state/pc_rate_limit.lock` 300s 自旋；须先过 `pre_pc_end_gate` 且 `localSC <= 0.50`。
- 知识检索：零 PyTorch，用 `core/kb_store.py` 的 FTS5；`wqb kb search "<q>" --top 7 --explore 3`
  只打单行表，正文按帖号 `wqb kb get <id> --lines 1:80` 定点读。

## 5. 地区附加线

### 5.1 GLB（唯一 COUNTRY 中性化、无 D0）
- 同时满足 AMER/APAC/EMEA 三分区 Sharpe ≥ 1（`LOW_GLB_*_SHARPE`）；1 个 GLB multi-sim 占 2 个并发槽，
  单批固定 4–5 条，禁 10 条打满。中性化白名单见 `regions.GLB.allowed_neutralizations`，选道先看 `radar`。

### 5.2 DEU / ATOM / ASI 备忘
- 机制读 `kb/rules/`；死路读 `dead-paths.md`；骨架读 `verified_skeletons.md`；症状弹药读
  `wqb-repair/references/`。`canonical/` 只收经复核结论（见其 `POLICY.md`）。
- ATOM 单数据集免 IS-LADDER、天然高 Margin 低换手；`inst_pnl`/`convert` 会隐式破坏资格。
- ASI/MEA 迁移目标必须 `maxTrade=ON`；慢信号 `maxTrade=OFF` 豁免不适用 ASI。
- `core/portfolio_score.py` 仅作 `alpha-index.tsv` 的 `rank_score` 辅助排序列，**不是准入门槛**。

## 6. 四层保存边界

| 层 | 内容 | 位置 | 规则 |
| :--- | :--- | :--- | :--- |
| L1 原始事实 | 回测原始 JSON、逐日 PnL | `campaigns/<id>/batches/`（gitignored） | 只落盘，不进对话 |
| L2 单行索引 | `alpha-index.tsv`、`batch_log.md`（每批 ≤3 行） | `campaigns/<id>/` | 对话只读索引行 |
| L3 快照/胶囊 | `CURRENT.json`（≤20KB + SHA256）、`context-capsule` | `campaigns/<id>/` / `.state/` | 压缩前冻结，按 hash+scope 复原，不符 fail-closed |
| L4 证死/模板 | 证死清单、Playbook、规则册 | `skills/*/references/`、`knowledge/`、`kb/rules/` | 记结论不记流水账 |

- `.state/` 与 `campaigns/*/batches/`、`pnl_store/` 由 `.gitignore` 排除，永不提交；快照/胶囊由
  `state_gov.py`（`freeze-handoff / save-current / capsule-save|restore / rollover-round`）管，
  `do_not_reload` 压缩后不复原。
- **跨轮续跑**：腿数用尽不是新建 campaign 的理由——`wqb state rollover-round --campaign <dir>` 把上轮
  `used_legs` 归档进 `prior_rounds_used_legs`、`round_id+1`、清零计数并重签 SHA256；`--max-legs` 只在此改
  （`wqb sim --max-legs` 仅作单批护栏，永不覆写赛道上限）。
- **预算配比**：`wqb brief -> budget_mix` 报探索腿/精修腿占比，目标 **70% 找新种子 / 30% 近线抢救**，
  越界打 `OUT_OF_BAND(70/30)`。**换库红线**：`prod_corr>0.75` 的独立代表 ≥3 个，或 ≥48 腿仍无
  `NEXT_ROUND_REPAIR` 以上候选——触发即换库（`brief -> rotate_library`），不是继续雕花。

## 7. 外环巡检与信号文件
- `start_daemon.bat` 是**单次巡检**（`kb sync-weekly` → 短路 `sync-fields` → 只读 `wqb daemon` → `exit /b`），
  由 Windows 任务计划驱动；**无 `:loop` / 无 `timeout /t`**，从不提交 Alpha。
- 熔断 `.state/STOP`（存在即中止）；暂停 `.state/PAUSE`（跳过本轮，exit 0）。
- `pipelines/harness_cli.py` 旧 `daemon` / job_queue 不在入口路径，仅历史兼容。

## 8. 回报规范

- stdout 只输出紧凑结论/TSV；进度与诊断走 stderr；按 exit code 分支，不靠解析人读文本。
- stdio 已 `line_buffering=True`，但**不要**把 `wqb` 接进吞退出码的管道（`| findstr` / `Select-Object`）；
  看尾部就 `wqb ... > out.txt 2>&1` 再读。
- 单批结束 stdout ≤ 15 行：批号、lint/dedup 结论、sim 模式、索引刷新行数、快照 SHA256 前 8 位。
- 汇报口径：已验证（PASS）/ 未验证（UNKNOWN + 原因）/ 已证死（附批次+日期+区域+失败归因）三段分开，
  不用“应该/大概”模糊 PENDING。
- 修改前披露：动手前用 ≤5 行说明复用的存量函数、新增/修改路径、行为差异；完成后只汇报验收结果与 diff 摘要。
- 提交按钮仅在 `skeptic_verdict == PASS` 且人工点击后由 `alpha_submitter` 执行并回读确权。
