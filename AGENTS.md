# WQB Alpha Harness — 全局宪法（AGENTS.md）

## 0. 零废话开工协议（最高优先级）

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

### 0.1 全自主执行与四条停机条件
仅 4 种可停机交卷：① `wqb review` 六维全绿（停 Web 确认台待人工拍板）；② 存在 `.state/STOP` 或用户喊停；
③ 账号认证/CAPTCHA 级真实阻塞；④ `TRACK_BUDGET_EXHAUSTED`（exit 42）。**禁止**中途向用户出选择题；
`wqb review` 有 `next_cmd` 就自主推进到底。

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

| 触发条件 | 加载技能 |
| :--- | :--- |
| 恢复会话 / 开工 / 冻结交接 | `wqb-orchestrator` |
| 选数据集 / 字段核实 / 经济假说 | `wqb-research` |
| 起草 8 式批（模板≤4 / AST≤50% / 原创·空桶≥4） | `wqb-generator` |
| 表达式落盘前 | `wqb-precheck` |
| 症状诊断 / 单变量手术 | `wqb-repair` |
| PC 前 / PC 后稳健审计 | `wqb-robustness` |
| 出口把关 / 穷尽声明 | `wqb-skeptic-gate` |
| 跨区/跨宇宙复制 | `wqb-migrate` |
| 收尾 / 证死 / 蒸馏 | `wqb-session-close` |

各技能的输入契约与退出条件在其 `.agents/skills/<name>/SKILL.md` 顶部，按需加载即可。

### 1.3 主控与矿工分工协议（单层派发，读写分离）
- **单赛道**：主会话直接按工序切换 Skill 续跑原 `campaigns/<id>/`（复用前缀缓存，不拆子代理）。
- **多赛道 / 正交分支**：主会话转为顶层调度者，每路独立 `campaigns/<track_id>/` 与独立四池预算
  （`400 / 80 / 16 / 8`，不均分），按 `.agents/MINER_AGENT.md` + ≤2KB 任务卡派发矿工；主会话此时
  **禁止亲自调 `wqb sim`**。
- **防失控**：仅允许**单层派发**（矿工严禁再派生、严禁自建/切换赛道目录）；并发由
  `SimSlotSemaphore`（8 槽 / GLB 4 槽）+ 动态 429 控制器排队，规则层不写死矿工数。
- **主控独占（矿工禁碰）**：① 跨支线聚类 `gate prune --campaigns …`；② 串行 `gate prodcorr --live`
  （exit `75` 延后重试，不当 REJECT）；③ PPA `UNCONFIRMED` 实时 `refresh_ppa_eligibility` 确权；
  ④ 黑盒 `wqb skeptic`；⑤ `state kb-append` 回写（`dead-paths` 默认 `confirmed=false`，永久拉黑须
  人工确认）；⑥ 达标候选送确认台（唯一提交出口）。

**KB 边界**：`kb search/get/read` 可并发只读；**严禁**子代理内 `wqb kb sync` 或改写 Layer 1。盲审在
Python 进程内黑盒执行（`skeptic_pack` 零 IS 数字发 LLM，`skeptic_evidence` 只给 `validate_verdict`，
裁决由 `write_signed_audit` 签名）；`verify-skeptic` 手工注入仅在 `WQB_ALLOW_OFFLINE_SKEPTIC_MOCK=1`
下可用。
## 2. 阶段与不可跳闸门

### 2.1 工序技能链（9 个 Skill）
按工序加载 `.agents/skills/wqb-<name>/SKILL.md`（路由见 §1.2）：`orchestrator`→`research`→`generator`→
`precheck`→**`sim`**→`repair`/`robustness`→`skeptic-gate`→`migrate`/`session-close`。

### 2.2 状态主干（单 trunk，不可回退）
`DRAFT` → `PRECHECKED` → `QUICK_SIMULATED` →（`wqb sim --upgrade-full <id>`）→ `SIMULATED(FULL)` →
`SCREENED`（EndGate + LocalSC）→ `PC_PASSED` → `ROBUST_PASSED` → `SKEPTIC_APPROVED` → `HUMAN_SUBMITTED`。
每级只前进；任一闸门 `UNKNOWN`/`REJECT` 即停，不跨级不回退。**QUICK→FULL 升阶**是唯一合法的
“同式重跑”：指纹表记 `sim_mode`，FULL 可覆盖同一 MD5 的 QUICK 记录一次，第二次 FULL 才判重。

### 2.3 不可跳闸门（缺一即停）
- **开工闸**：`state check-constitution` + `CURRENT.json` SHA256 校验；不符 fail-closed，不按旧快照续跑。
- **预检闸**：`precheck --draft <json> --channel …` 必须 exit 0；双标场景可加 `--allow-ppa-dual`。
- **回测闸**：`sim` 前强制预检；批大小按 `core/batch_policy.py`（单区 2–10；GLB 4–5）。
- **质量闸**：`gate screen` → `prune` → `end-gate` → `selfcorr` → `robust` → `skeptic` → `prodcorr --live`；任一 `UNKNOWN` 即停（**唯一例外**：PPA `end-gate` 仅因 `unknown_sources == ["ppa_unconfirmed"]` 报 `UNKNOWN` 时，允许主控继续跑 `gate prodcorr --channel PPA --live` 触发 `power-pool` 并刷新终态）。
- **出口闸**：`wqb-skeptic-gate` 裁决必须 `PROCEED`；含 `PENDING` 的假达标包一律 `REJECT`。
- **提交闸**：仅确认台点击后由 `alpha_submitter` 执行并回读确权。

### 2.4 五档流转状态机（`gates.py:classify_next_round_action`，唯一口径）
一条结果只落**第一个**命中的档，高档指标永不为低档开脱：

| 档 | 判定（D1；D0 括号内） | 允许的下一步 |
| :--- | :--- | :--- |
| `DROP_HARD` | 厂字平尾 / 死因子 / `UNITS` / 换手<1% / 集中度>50% | 淘汰，写 `failure_reason` |
| `DROP_WEAK` | `|Sharpe|<0.60`（D0 <0.90） | 淘汰；**仅当 ≥4 个算子族全弱**才计入字段证死 |
| `NEXT_ROUND_DIAGNOSE` | `0.60≤|Sharpe|<0.80` 或 `Sharpe≤-0.80`（D0 0.90–1.15） | 单变量遍历（Universe→中性化→Decay），≤8 腿（独立账本）；强负值标 `FLIP_CANDIDATE` |
| `NEXT_ROUND_REPAIR` | `Sharpe≥0.80` 且 `Fitness≥0.45`，未达晋级线 | `|corr|≤0.50` 去重后 `--mode repair`，≤2 轮 / ≤16 腿；2 轮 0 达标即 `REPAIR_EXHAUSTED` |
| `PROMOTE_FULL` | 达 §4.2 晋级线（Sharpe 容差 −0.05） | 动 `audit_reserve` 跑 `wqb sim --upgrade-full` |

结果写进 `alpha-index.tsv -> next_action` 并在 `wqb brief` 汇总；分歧只准在此函数内改。
## 3. 质量通则

### 3.1 表达式卫生（`expression_gate.py` 硬拦截）
- 禁常数权重合成（`0.5*a + 0.5*b`）→ 用 `add(a,b)` 或先 `rank` 再合成；禁 `+0.001` 救 NaN；禁裸 VECTOR。
- `group_backfill` 单式 ≤ 2；算子总出现 ≤ 24、不同 ≤ 16（`settings.yaml -> expression_gate` 为准）。
- 探索批不同骨架 ≥4、同骨架仅换窗口 ≤2（`--mode explore`）；修复批用 `--mode repair`。
- MD5 查重指向 `.state/global_sim_fingerprints.sqlite`；仅改窗口/阈值按伪变异打回。

### 3.2 换手 / Fitness / PC / 探针
- 降换手优先 `settings.decay`（目标 15–25%），不要在式内套 `ts_mean`；Turnover <12.5% 后再压无效。
- `LOW_2Y_SHARPE`：先算 `全期Sharpe / 2Y_Sharpe`（`>2.0` 判信号过期不救）；可救时先换中性化或降 `decay`（绝不调高 `decay`），慢信号可试 `maxTrade=OFF`（ASI 必须 ON）。
- 降 PC 按 `gate prodcorr` 的 `pc_action` 分档：`0.70–0.75` 靠门控（`trade_when`/`if_else`）、变化量（`ts_delta`）或 `quantile` 改持仓；`0.75–0.85` 换低 `alphaCount` 字段+结构组合改；`≥0.85` 直接换库/换市场。单改窗口无效，不盲目切 `STATISTICAL` 中性化。
- 算子无安全/危险之分：不熟的先查 `data/operators_registry.json`，单腿探针确认量纲方向；一批探针
  `算子形态 N >= 3`，连续 3 批 `N = 1` → 强制换主算子族。
- 每 100–200 次模拟四选一：优化母本 / 跨轴迭代 / 升阶 / 斩线；禁"再看看"。
- 提交前 Zero-IS 盲审（先逻辑量纲、后 IS 数字），给 ≥2 条对立方风险 + 去冗余消融。

## 4. 通道门槛

### 4.1 算子上限按通道分流（**分两期**）
**搜索期**（explore/diagnose/repair/robust/probe）：Lesson 61 只打标签
`route_hint="PPA_NATIVE_SHAPE"`，**绝不阻断回测**；裸探针与定版骨架在搜索中一律合法，绝不硬拼
垃圾字段躲分流（归因会被毁掉）。**提交期**（`preflight_check_alpha`）：仅当纯 RA 且 PPA 额度已满
（或未勾 `--allow-ppa-dual`）时拦截 `ppa_forced_route`，提示正交双腿扩宽或走 PPA。
- **PPA 槽**：始终 `genius_distinct_ops ≤ 8` 且 `fields ≤ 3`（平台硬限制）；非 PPA 槽的
  `unique_ops > 8` / `non_group_fields > 3` 仅作**提交期**准入（总调用 ≤ 24）。
  `ts_backfill`/`group_backfill` 免计唯一算子，6 个分组字段不计字段数。
- **双标豁免**：`[Power Pool + ATOM]` 单字段可用 `--allow-ppa-dual`；`delay==0` 天然豁免。
- 计数看**唯一算子**；平台 `operatorCount` 是调用总数。
- `inst_pnl()`/`convert()` 隐式引入 `pv1`，破坏 ATOM 资格；需 ATOM 时改显式字段运算。

### 4.2 通道指标（完整速查表见 `kb/rules/routing_and_genius.md §7`）

| 指标 | RA（D1/D0） | ATOM | PPA |
| :--- | :--- | :--- | :--- |
| Sharpe | 1.25 / 1.55 | 同 RA（limit ×0.68） | 1.15 |
| Fitness | 0.75 / 1.00 | 同 RA（limit ×0.68） | 0.60 |
| 2Y Sharpe | 0.50 | 0.50 | 0.50 |
| PC 硬线 | 0.70 | 同 RA | **0.50** |
| SC 硬线 | 0.50 | 同 RA | 同 RA |

> **`×0.68` 只打折平台失败项的 limit，不是 ATOM 的晋级线**——ATOM 的 Sharpe/Fitness 线与 RA 相同。
> Margin 按区域（USA 8 / EUR 10 / GBR·DEU·ASI·GLB 15 / IND·MEA 20 bps）；PPA 取 `max(5, 底线×0.5)`，
> 只决定挂不挂 Tag，不判死。**QUICK 只判结构性硬伤**（`UNITS`/集中度>50%/换手<1%），平台按 RA 标准
> 打的 `LOW_SHARPE` 只决定 `next_action`（§2.4），不判死。口径细节见 `kb/rules/routing_and_genius.md`。

**PPA `UNCONFIRMED` 双边界**（三态：`ELIGIBLE` / `UNCONFIRMED` / `NOT_ELIGIBLE`）：
- 入闸（`screen`）：`UNCONFIRMED` **不判 REJECT**，标 `PENDING_REVIEW` 放行（平台没写全分类≠没资格）。
- 出闸（`end_gate`/确认台）：**fail-closed**。须平台具名 Power Pool 成员 **且** `POWER_POOL_CORRELATION`
  出终态才 `confirmed`；否则 `UNKNOWN`，按钮不亮。`NOT_ELIGIBLE` 直接 `CLOSE`（不得依赖 screen 先跑）。
- 唯一升级路径：主控先跑 `gate prodcorr --channel PPA --live`（触发 `/correlations/power-pool` 并自动刷新 `/alphas/{id}`），必要时补 `wqb review --refresh-ppa --live`；空区域（`verified_empty=true`）刷新后仍 `PENDING` 时在确认台标 `PENDING_REVIEW` 交人工核查，绝不自动签发 `PASS`。

### 4.3 双标与 Pyramid
- `[Power Pool + ATOM]` 双标不占纯 PPA 每日 1 / 每月 10 提交限额；ATOM 免 IS-LADDER。
- Pyramid 桶 = `region × delay × category`；站满 3 个即换桶，同桶不堆到 6+；单 Alpha ≤2 数据类别；
  单数据集/单区域占比 ≤30%。

### 4.4 进程锁 / 并发 / 检索（细节见 `docs/OPERATIONS.md`）
- **ProdCorr 固定单并发串行**（禁串行仅针对 `sim`，不含 PC）：`ProdCorrLock` 按 `settings.yaml` 自适应间隔，遇 429 遵 `Retry-After`；超时 exit `75` 仅延后重试，非 REJECT。
- 并发由 `SimSlotSemaphore`（8 槽 / GLB 4 槽）+ 动态 429 控制器统一排队；规则层不写死矿工数。
- 知识检索：`kb search --top 7 --explore 3` 只打单行表，正文按帖号 `kb get <id> --lines 1:80`。

## 5. 地区附加线

### 5.1 GLB（唯一 COUNTRY 中性化、无 D0）
- AMER/APAC/EMEA 三分区 Sharpe ≥ 1（`LOW_GLB_*_SHARPE`）；1 个 GLB multi-sim 占 2 槽，单批固定 4–5 条，
  禁 10 条打满。中性化白名单见 `regions.GLB.allowed_neutralizations`，选道先看 `radar`。

### 5.2 DEU / ATOM / ASI 备忘
- 机制读 `kb/rules/`；死路读 `dead-paths.md`；骨架读 `verified_skeletons.md`；症状弹药读
  `wqb-repair/references/`；`canonical/` 只收经复核结论（见其 `POLICY.md`）。
- ATOM 单数据集免 IS-LADDER、天然高 Margin 低换手；`inst_pnl`/`convert` 隐式破坏资格。
- ASI/MEA 迁移目标必须 `maxTrade=ON`；`maxTrade=OFF` 豁免不适用 ASI。
- `core/portfolio_score.py` 只是 `rank_score` 辅助排序列，**不是准入门槛**。
## 6. 保存边界与三层退出标准

**保存边界**（S1–S4；与下文退出层 L1–L3 是两套编号，勿混）：

| 层 | 内容 | 位置 | 规则 |
| :--- | :--- | :--- | :--- |
| S1 原始事实 | 回测原始 JSON、逐日 PnL | `campaigns/<id>/batches/`（gitignored） | 只落盘，不进对话 |
| S2 单行索引 | `alpha-index.tsv`、`batch_log.md` | `campaigns/<id>/` | 对话只读索引行 |
| S3 快照/胶囊 | `CURRENT.json`（≤20KB + SHA256）、`context-capsule` | `campaigns/<id>/` / `.state/` | 压缩前冻结，复原不符即 fail-closed |
| S4 证死/模板 | 证死清单、Playbook、规则册 | `skills/*/references/`、`knowledge/`、`kb/rules/` | 记结论不记流水账 |

- `.state/`、`campaigns/*/batches/`、`pnl_store/` 由 `.gitignore` 排除，永不提交；快照/胶囊由
  `state_gov.py` 管（子命令见 `docs/OPERATIONS.md`），`do_not_reload` 压缩后不复原。
- **跨轮续跑**：腿数用尽不是新建 campaign 的理由——`wqb state rollover-round --campaign <dir>` 把上轮
  `used_legs` 归档进 `prior_rounds_used_legs`、`round_id+1`、清零并重签 SHA256；`--max-legs` 只在此改。
- **预算配比**：`brief -> budget_mix` 目标 **70% 新种子 / 30% 近线抢救**。

**三层退出标准**（放弃与判死是两件事，禁止靠 AI 口头自觉）：

| 层 | 单位 | 触发 | 后果 |
| :--- | :--- | :--- | :--- |
| **L1** `REPAIR_EXHAUSTED` | 单一公式 | 满 2 轮 / 16 腿仍 0 达标 | 只弃该式，不判字段族或数据集死 |
| **L2** `FROZEN` 轴冻结 | 字段族 × 骨架 × 中性化 | 同轴连续 3 批 `STALL_WARN` / 5 批 `FORCE_PIVOT` | `brief -> stall` 写 `frozen_axes.json`，`precheck` **硬拦截**；换任一组件即解冻。近门修复窗口内豁免 |
| **L3** `DEAD` 永久判死 | 数据集 / 机制 | ≥20 有效行 + ≥3 主题 + ≥2 中性化轴，且有 HMAC 签名 `exhaustion PROCEED`（含 `untested_paths` 2–3 条） | 只落 `confirmed=false` 候选；人工 `wqb state confirm-dead` 后才是永久 `DEAD` |

**换库红线**（只转移算力，不写永久黑名单）：`prod_corr>0.75` 独立代表 ≥3，或达 L3 覆盖仍无
`NEXT_ROUND_REPAIR` 以上 → `brief` 报 `FROZEN_READY`；覆盖不足改报 `NOT_READY_FOR_EXHAUSTION`
并列出未覆盖的算子主题/中性化轴。

## 7. 外环巡检与信号文件
- 熔断 `.state/STOP`（存在即中止本轮）；暂停 `.state/PAUSE`（跳过本轮，exit 0）。
- `start_daemon.bat` 是**单次巡检**，由 Windows 任务计划驱动，**从不提交 Alpha**；实现与历史
  兼容说明见 `docs/OPERATIONS.md`。

## 8. 回报规范

- stdout 只输出紧凑结论/TSV；进度与诊断走 stderr；按 exit code 分支，不靠解析人读文本。
- 单批结束 stdout ≤ 15 行：批号、lint/dedup 结论、sim 模式、索引刷新行数、快照 SHA256 前 8 位。
- 汇报口径三段分开：**已验证（PASS）/ 未验证（UNKNOWN + 原因）/ 已证死（批次+日期+区域+归因）**，
  不用“应该/大概”模糊 PENDING。
- 提交按钮仅在 `skeptic_verdict == PROCEED` 且人工点击后由 `alpha_submitter` 执行并回读确权。
- 其余输出/披露细则见 `docs/OPERATIONS.md`。
