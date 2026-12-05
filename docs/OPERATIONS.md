# WQB Alpha Harness — 运维手册（docs/OPERATIONS.md）

> 本文件收留**纯工程 / 运维实现细节**，从 `AGENTS.md` 移出以压缩宪法体积。
> 宪法管底线与判定口径；进程锁、外环巡检、输出规范这类"怎么实现"的内容在这里。
> 数值阈值仍以 `wqb_harness/config/settings.yaml` 为唯一权威源。

## 1. 进程锁与并发控制

- Windows 无 `fcntl`：鉴权锁用 `core/wqb_adapter.py:ProdCorrLock` 与
  `core/sim_slot_semaphore.py` 的 `msvcrt` / 原子锁文件实现。
- 3 小时 Session 由 `auth.create_session()` 带锁读写 `.state/.brain_session.json`；
  遇 401 加锁刷新一次，遇 CAPTCHA 立即停机（不自动重试、不绕验证）。
- **ProdCorr 单并发**：`.state/pc_rate_limit.lock` 300s 自旋；须先过 `pre_pc_end_gate`
  且 `localSC <= 0.50`。超时返回 exit `75`（`PRODCORR_LOCK_BUSY`），语义是
  "槽位忙，稍后重试"，**不是对该 Alpha 的裁决**——不得据此写 REJECT。
- **SimSlotSemaphore**：跨进程全局并发槽，账号级 8 槽 / GLB 4 槽（一个 GLB multi-sim
  占 2 槽）。动态 429 控制器在其内升降（连续成功 5 次 +1，1 次 429 立即降级）。
  规则层**不人为写死矿工并发数**——并发由这一层统一排队，派生更多矿工只会让它们排队。
- 槽位 token 心跳过期（`sim_slot_stale_after_s`）即回收，进程被杀后不会永久占槽。

## 2. 外环巡检与信号文件

- `start_daemon.bat` 是**单次巡检**：`kb sync-weekly` → 短路 `sync-fields` → 只读
  `wqb daemon` → `exit /b`。由 Windows 任务计划驱动；**无 `:loop` / 无 `timeout /t`**，
  永不提交 Alpha。
- 熔断 `.state/STOP`（存在即中止本轮）；暂停 `.state/PAUSE`（跳过本轮，exit 0）。
- `pipelines/harness_cli.py` 的旧 `daemon` / job_queue 不在入口路径，仅历史兼容保留。

## 3. 知识检索实现

- 零 PyTorch：`core/kb_store.py` 用 SQLite FTS5。
- `wqb kb search "<q>" --top 7 --explore 3` 只打单行摘要表；正文按帖号
  `wqb kb get <id> --lines 1:80` 定点读。**永不整库灌入上下文。**

## 4. 输出与回报规范

- stdout 只输出紧凑结论 / TSV；进度与诊断走 stderr；按 exit code 分支，不靠解析人读文本。
- stdio 已 `line_buffering`；**不要**把 `wqb` 接进吞退出码的管道
  （`| findstr` / `Select-Object`），看尾部用 `> out.txt 2>&1` 再读。
- 单批结束 stdout ≤ 15 行：批号、lint/dedup 结论、sim 模式、索引刷新行数、快照 SHA256 前 8 位。
- 汇报口径三段分开：**已验证（PASS）/ 未验证（UNKNOWN + 原因）/ 已证死（批次+日期+区域+失败归因）**，
  不用"应该/大概"模糊 PENDING。

## 5. 改动前披露

动手前用 ≤5 行说明：复用的存量函数、新增/修改的路径、行为差异；完成后只汇报验收结果与 diff 摘要。

## 6. 状态文件治理

- `.state/` 与 `campaigns/*/batches/`、`pnl_store/` 由 `.gitignore` 排除，永不提交。
- 快照 / 胶囊由 `state_gov.py` 管理：`freeze-handoff / save-current / verify-current /
  save-capsule / verify-capsule / rollover-round / confirm-dead`。
- `do_not_reload` 列表中的内容在上下文压缩后不复原。

Git 分支、Issue/PR 门禁与发版流程见 docs/GIT_WORKFLOW.md。
