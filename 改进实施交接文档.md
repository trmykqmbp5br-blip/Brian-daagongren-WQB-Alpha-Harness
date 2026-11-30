# WQB Alpha Harness — 改进实施交接文档（v2 · 已归档）

> ⚠️ **本文是历史实施计划，T00–T21 已全部完成，请勿按它重新实施。**
> **当前状态与实验运行手册见 `实验交接文档.md`（v3）。** 本文仅作历史记录；§3 代码事实已过期（如“不是 git 仓库”）。
> **已有系统说明**见 `项目交接与架构说明.md`（下称"旧手册"）。本文只描述**要改什么、怎么改、如何验收**。

---

## 目录

- §0 工作协议（必读，违反即停）
- §1 目标与用户决策
- §2 进度表（每完成一个任务必须更新）
- §3 当前代码事实（已核实，实施前请勿假设别的）
- §4 目标架构
- §5 任务卡 T00–T21
- §6 附录：数据库新增表、配置新增键、状态机、术语

---

## §0 工作协议（必读）

### 0.1 绝对红线（任何任务都不得违反）

1. **永不实现、暴露或调用 `submit_alpha`**（提交 Alpha 到平台）。平台最高写操作只允许 `mark_alpha_blue`。
2. **永不在仓库中明文写入账号密码 / Cookie / Token**。测试夹具中出现的邮箱、Cookie、`Authorization` 头必须脱敏为 `***`。
3. **永不删除或手工改写 `wqb_harness/data/wqb_state.db`**。任何 schema 变更必须写成幂等迁移（`CREATE TABLE IF NOT EXISTS` / 先查列再 `ALTER TABLE ADD COLUMN`），且迁移前自动备份（见 T00）。
4. **未经用户明确授权，不得运行任何消耗真实回测额度的命令**（即不带 `--dry-run` 的 `enhance / probe-fields / ingest-optimize / prepare-audit / daemon`，以及 `scripts/smoke_live.py`）。标 🔴 的步骤必须先停下来问用户。
5. **不得削弱已有守门规则**：Exact-4 批量回测（每批必须正好 4 条表达式）、90 天已提交字段禁用、ProdCorr 300 秒跨进程冷却锁、预算必须是 4 的正整数倍。如任务明确要求修改某条规则，只改那一条。
6. **测试中不得访问网络**。所有测试用假对象（fake / mock）或录制夹具。真实网络测试必须标 `@pytest.mark.live` 并默认跳过。

### 0.2 每个任务的标准流程

```text
1. 读本任务卡全部内容 + "涉及文件"中列出的每个文件（用 read_file 全文读，不要只看片段就改）。
2. git status 确认工作区干净；若不干净，先停下报告。
3. git checkout -b task/Txx-简称
4. 按"步骤"逐条实现。每完成一条子步骤就跑一次相关测试。
5. 跑全量测试：  .\.venv\Scripts\python.exe -m pytest -q wqb_harness/tests/
   必须全部通过（数量 ≥ 改动前数量）。
6. 执行任务卡的"验收命令"，把输出贴进提交说明。
7. git add -A ; git commit -m "Txx: <一句话>" ; git checkout main ; git merge --no-ff task/Txx-简称
8. 更新 §2 进度表（状态、日期、测试数、备注），单独提交 "docs: progress Txx"。
```

### 0.3 遇到以下情况立即停下并向用户报告（不要自行猜测）

- 任务卡写着 🔴（需要用户授权 / 用户提供参数）。
- 平台真实返回的格式和本文描述不一致。
- 需要修改红线规则。
- 同一个测试修了 3 次仍失败。
- 需要新增第三方依赖（本项目原则：尽量只用标准库 + 现有依赖 `requests / pandas / numpy / pydantic / pyyaml / bs4 / jinja2 / tqdm`）。

### 0.4 编码规范

- Python 3.12，`from __future__ import annotations`，全部函数写类型注解。
- 配置一律从 `wqb_harness/config/settings.yaml` 读取（通过 `core/config.py::load_settings`），**代码里不写魔法数字**；新增配置键必须带默认值和中文注释，并登记到 §6.2。
- 新模块配套新测试文件 `wqb_harness/tests/test_<模块名>.py`。
- 日志用 `logging.getLogger(__name__)`，禁止 `print`（CLI 最终输出除外）。
- SQLite 访问统一走 `StorageManager`，不要在业务代码里散写 `sqlite3.connect`。

### 0.5 常用命令

```powershell
cd "D:\Brian 打工人"
.\.venv\Scripts\python.exe -m pytest -q wqb_harness/tests/                  # 全量测试
.\.venv\Scripts\python.exe -m pytest -q wqb_harness/tests/test_xxx.py -k yy # 单测
.\.venv\Scripts\python.exe -m wqb_harness.pipelines.harness_cli status --dry-run --region USA
.\start_web.bat                                                             # Web 控制台
```

---

## §1 目标与用户决策

### 1.1 用户已确认的目标

| 项 | 决定 |
|---|---|
| 回测额度 | **拉满**：每日额度尽量用完，并发跑满 |
| 主目标 | **组合 Sharpe**：每个候选的价值 = 加入现有已提交组合后的组合 Sharpe 增量（ΔSharpe） |
| 人工参与 | **只做最终确认**：系统自动跑完全流程，人只在"待确认"页批量勾选通过/拒绝；通过后由人自己去官网提交 |

### 1.2 🔴 待用户提供的参数（实施到相关任务时问用户；未提供前用默认值并在日志警告）

| 参数 | 配置键 | 默认值 | 用于 |
|---|---|---|---|
| 每日回测上限（条） | `quota.daily_sim_limit` | `0`（=未设置，守护进程拒绝启动实盘） | T10 |
| 额度重置时区 | `quota.reset_timezone` | `"UTC"` | T10 |
| 最大并发批数 | `simulation.max_concurrent_batches` | `2` | T09 |
| 组合口径 | `portfolio_objective.scope` | `"all_regions"` | T05 |
| 通知 Webhook | 环境变量 `WQB_NOTIFY_WEBHOOK` | 空（只在网页显示） | T13 |
| AI 提供方 | `llm.provider` | `"antigravity_cli"` | T11 |

---

## §2 进度表

| ID | 任务 | 优先级 | 依赖 | 状态 | 完成日期 | 测试数 | 备注 |
|---|---|---|---|---|---|---|---|
| T00 | 版本控制、基线与自动备份 | P0 | — | ✅ | 2026-11-30 | 76 | git 基线 + baseline-v1；core/backup.py 在线备份；_init_db 迁移前自动快照；+5 测试 |
| T01 | Web 控制台安全加固 | P0 | T00 | ✅ | 2026-11-30 | 77 | Token 注入/校验 + Origin + Content-Type；后台任务改子进程；+1 测试 |
| T02 | 健壮 HTTP 层（重试/续登/限流） | P0 | T00 | ✅ | 2026-11-30 | 87 | core/http_client.py：401 续登/429/5xx/总超时/额度关键字/recorder 脱敏；适配层全部改走 self.http；+10 测试 |
| T03 | 切断 `D:\打工人` 代码依赖 | P0 | T02 | ✅ | 2026-11-30 | 92 | core/auth.py + core/brain_api.py；适配层移除动态加载旧模块；旧目录仅作凭据数据；+5 测试 |
| T04 | 🔴 冒烟实盘 + 录制夹具 | P0 | T03 | ✅ | 2026-11-30 | 98 | 用户授权；4 次回测+ProdCorr 0.9915；夹具已脱敏；修正 PnL Retry-After 轮询；+6 回放测试 |
| T05 | 组合打分函数 | P1 | T00 | ✅ | 2026-11-30 | 105 | core/portfolio_score.py；alphas_record +5 列+索引；get_all_os_pnls/update_alpha_score；+7 测试 |
| T06 | 全流程接入组合打分 | P1 | T05 | ✅ | 2026-11-30 | 107 | 回测即打分入库；PROMISING/剪枝/选母本/终审按 score；Web 按分排序；rescore CLI；+2 测试 |
| T07 | 官方阈值统一 | P1 | T04 | ✅ | 2026-11-30 | 109 | official_check_limits 表；passes_official_checks；Stage A 官方 limit 乘数；配置注释；+2 测试 |
| T08 | 任务队列 + 守护进程 | P1 | T06 | ✅ | 2026-11-30 | 114 | job_queue/daemon_state；Scheduler 原子领取/退避/恢复；Planner；daemon/queue CLI；start_daemon.bat；+5 测试 |
| T09 | 并发回测 | P1 | T08 | ✅ | 2026-11-30 | 116 | SimSlotPool 并发槽位+shrink；busy_timeout=30000；submit 包在槽内；+2 测试 |
| T10 | 每日额度账本 | P1 | T08 | ✅ | 2026-11-30 | 121 | quota_ledger；QuotaGuard 原子预约/跨日/预留比例；SimBudgetTracker 接入；Web 显示；+5 测试 |
| T11 | AI 环节全自动 | P1 | T08 | ✅ | 2026-11-30 | 124 | AutoTaskRunner 信封→LLM→校验写回；harness.mode=auto_llm；+3 测试（含重试） |
| T12 | 人工确认页 | P1 | T06 | ✅ | 2026-11-30 | 125 | review_decisions；PENDING_REVIEW 状态机；批量通过/拒绝 API + 前端标签；BLUE→APPROVED 迁移；+1 测试 |
| T13 | 通知 | P2 | T08 | ✅ | 2026-11-30 | 127 | notifications 表；Notifier 去重+webhook；Web 通知 API；+2 测试 |
| T14 | 漏斗与 ROI 看板 | P2 | T06 | ✅ | 2026-11-30 | 130 | metrics.py SQL 聚合；template_id 列；metrics CLI/Web API；+3 测试 |
| T15 | 防过拟合 | P2 | T06 | ✅ | 2026-11-30 | 132 | family_id/dsr 列；deflated_sharpe（标准库）；家族继承；配置开关；+2 测试 |
| T16 | 分散化雷达驱动选题 | P2 | T08, T14 | ✅ | 2026-11-30 | 133 | DiversificationRadar 目标打分（gap/corr/hit/pyramid）；next_targets；+1 测试 |
| T17 | 知识库版本化与回滚 | P2 | T00 | ✅ | 2026-11-30 | 134 | kb_history write_with_history/list_versions/rollback；CLI kb-history/kb-rollback；+1 测试 |
| T18 | 自适应额度分配 | P3 | T14, T16 | ✅ | 2026-11-30 | 136 | Allocator Beta Thompson 采样+探索率；window_days 配置；+2 测试 |
| T19 | 回放演练模式 | P3 | T04 | ✅ | 2026-11-30 | 138 | core/replay_adapter.py 真实回放+确定性合成；dry_run_adapter 重导出；--replay CLI；+2 测试 |
| T20 | 运维（备份/日志/自启/看门狗） | P2 | T08 | ✅ | 2026-11-30 | 141 | logging_setup 轮转；KB zip 备份；磁盘/心跳；install_autostart.ps1；+3 测试 |
| T21 | 工程整理 | P3 | 全部 | ✅ | 2026-11-30 | 141 | 历史报告移入 docs/archive；docs/README；AGENTS.md 更新工作流+红线；v0.2.0；storage.py 拆为 storage/ 包（mixins）；harness_cli.py 拆出 pipelines/cli/ 处理器模块；导入路径兼容；quota=5000 |

状态图例：⬜ 未开始 · 🟨 进行中 · ✅ 完成 · ⛔ 阻塞（备注写原因）

---

## §3 当前代码事实（2026-11-30 已核实）

> 实施时以这里为准；如发现与代码不符，以代码为准并在进度表备注。

| # | 事实 | 位置 | 影响任务 |
|---|---|---|---|
| F1 | **项目不是 git 仓库**，无任何版本控制 | 根目录 | T00 |
| F2 | 71 项测试全部通过，全部离线（使用 `DryRunWQBAdapter` / mock） | `wqb_harness/tests/` | 全部 |
| F3 | `WQBAdapter` 默认从 `D:\打工人` 动态加载 `brain_runtime.py`、`ace_lib.py`、`tools/workflow_brain_sessions.py`（环境变量 `WQB_LEGACY_ROOT` 可改） | `core/wqb_adapter.py` L41, L394–413 | T03 |
| F4 | `submit_multi_simulation` 是**同步阻塞**的：提交 → 轮询 → 拉每个子回测 → 拉 PnL → 拉年度统计，一批跑完才返回；轮询循环**没有总超时、没有 401 续登、没有 429/5xx 退避**，只处理了 `Retry-After` 头 | `core/wqb_adapter.py` L706–859 | T02, T09 |
| F5 | 已有在途批次恢复：按批次 sha256 存 `inflight_batches`，重跑同一批时只 GET 不重投 | 同上 L731–783 | T02, T09 |
| F6 | 组合边际 Sharpe 函数已存在：`compute_portfolio_marginal_sharpe`（各 Alpha 日收益按波动率标准化后等权合成） | `core/local_corr.py` L114–179 | T05 |
| F7 | **ΔSharpe 只在终审中计算并展示，不参与任何筛选、排序或门控**；增强阶段按 Sharpe/Fitness 阈值筛选（`tier_thresholds`） | `pipelines/final_auditor.py` L215–253；`pipelines/enhancer.py` L234–277, L317–352 | T06 |
| F8 | `get_os_pnls(region)` 只取单一区域的 OS PnL | `core/storage.py` L530 | T05 |
| F9 | 预算控制是每条命令一个 `SimBudgetTracker(max_sims)`，没有每日累计 | `pipelines/enhancer.py` L26–55 | T10 |
| F10 | Web POST 只校验 `Host` 头为 127.0.0.1/localhost，**无 Token、无 Origin 校验**，`_read_json_body` 不检查 Content-Type → 任意网页可伪造请求触发真实回测/标蓝（CSRF） | `web/server.py` L340–348, L249–252 | T01 |
| F11 | Web 后台任务在**同进程线程**中运行 `harness_cli_main`，并用 `redirect_stdout` 抓日志——这是进程全局的，多任务并发时日志会串、会互相干扰 | `web/server.py` L83–109 | T01 |
| F12 | Web 端 `prepare-audit` 默认 `skip_prod_corr=True` | `web/server.py` L432 | T06 |
| F13 | 前端所有请求集中在 `apiGet` / `apiPost` 两个函数 | `web/static/app.js` L27, L34 | T01 |
| F14 | 换手硬拦截 `max_turnover: 0.40`；Stage A 禁微调门槛 Sharpe>1.40 & Fitness>0.90；tier3 门槛 1.25/0.85；终审 step1 门槛 1.0 —— **多套阈值互不一致** | `config/settings.yaml` | T07 |
| F15 | `run_phase2.py` 不是死代码：`DryRunWQBAdapter` 定义在这里，被 `harness_cli.py` L64 和 3 个测试导入 | `pipelines/run_phase2.py` L44 | T19, T21 |
| F16 | `StorageManager._connect` 每次调用新建连接，`timeout=30`，WAL 模式 → 多线程各自调用是安全的 | `core/storage.py` L257–262 | T09 |
| F17 | SQLite 版本 3.53.1（支持 `RETURNING`、`UPSERT`） | `.venv` | T08 |
| F18 | 已有 LLM 客户端，支持 `openai_compatible / gemini / antigravity_cli / mock` | `core/llm_client.py` L390 `create_llm_client` | T11 |
| F19 | 标蓝：`PATCH /alphas/{id}` `{"color":"BLUE","regular":{"description":...}}` | `core/wqb_adapter.py::mark_alpha_blue` | T12 |

---

## §4 目标架构

```mermaid
flowchart TD
    subgraph Daemon["守护进程 harness_cli daemon（T08）"]
        P["Planner 规划器<br/>每 30s 检查队列水位"] --> Q[("job_queue 表")]
        Q --> WS["Sim Workers × N（T09）<br/>受 QuotaGuard（T10）约束"]
        Q --> WL["LLM Worker × 1（T11）"]
        Q --> WM["Misc Worker × 1<br/>同步 OS / 雷达 / 备份"]
    end
    R["分散化雷达（T16）"] --> P
    WS --> API["BrainHttp（T02）+ brain_api（T03）"]
    API --> BRAIN[(WQ BRAIN 平台)]
    WS --> S["portfolio_score（T05）<br/>每条回测完立即打分"]
    S --> DB[("wqb_state.db")]
    WL --> DB
    DB --> RV["待确认页（T12）"]
    RV -->|"通过：标蓝"| API
    RV --> N["通知（T13）"]
    DB --> M["漏斗看板（T14）"]
    M --> R
```

**核心原则**：

1. 所有"挖掘动作"都变成 `job_queue` 里的一条任务，由守护进程消费，人不再手动敲命令。
2. **唯一的价值标尺是 `portfolio_score`**（基于 ΔSharpe），所有阶段都用它排序。单条阈值只保留平台官方硬门槛。
3. 人只出现在"待确认页"一个地方。

---

## §5 任务卡

---

### T00 版本控制、基线与自动备份（P0）

**目标**：建立 git 仓库，保证后续每一步可回滚；数据库迁移前自动备份。

**涉及文件**：新建 `.gitignore`、`wqb_harness/core/backup.py`、`wqb_harness/tests/test_backup.py`；修改 `wqb_harness/core/storage.py`（`_init_db`）。

**步骤**：

1. 在 `D:\Brian 打工人` 新建 `.gitignore`，内容：
   ```gitignore
   .venv/
   __pycache__/
   *.pyc
   .pytest_cache/
   wqb_harness/data/*.db
   wqb_harness/data/*.db-wal
   wqb_harness/data/*.db-shm
   wqb_harness/data/*.lock
   wqb_harness/data/backups/
   wqb_harness/kb/external/*.db
   wqb_harness/workspace/
   wqb_harness/reports/
   wqb_harness/logs/
   wqb_harness/tests/fixtures/live/**/raw_unscrubbed/
   .env
   ```
   注意：`operators_registry.json`、`sim_options_snapshot.json`、`kb/decision_trees/`、`kb/playbooks/`、`kb/blockers/`、`kb/memory/` **要纳入版本控制**。
2. 执行：
   ```powershell
   git init ; git add -A ; git commit -m "baseline: Phase 0-3 + A-D handover (71 tests)" ; git tag baseline-v1
   ```
3. 新建 `core/backup.py`：
   ```python
   def backup_sqlite(db_path: Path, backup_dir: Path, *, keep: int = 14, tag: str = "") -> Path | None:
       """用 sqlite3 在线备份 API（src.backup(dst)）复制数据库到
       backup_dir/<stem>_<YYYYmmdd_HHMMSS><_tag>.db；库文件不存在返回 None；
       超出 keep 份时按修改时间删除最旧的同 stem 备份。"""
   ```
4. 在 `StorageManager._init_db` 执行任何迁移之前：若 db 文件已存在且本次将新增表或列，调用 `backup_sqlite(db, data_dir/"backups", tag="pre_migration")`。实现方法：先查 `sqlite_master` 和 `PRAGMA table_info`，判断是否需要迁移，需要时才备份。
5. 测试 `test_backup.py`：用临时目录建库 → 备份 → 校验备份可打开、行数一致；写 16 次 → 只剩 14 份。

**验收**：`git log --oneline` 至少 2 条；全量测试通过；`test_backup.py` 通过。

---

### T01 Web 控制台安全加固（P0）

**目标**：杜绝其他网页伪造请求（CSRF）；后台任务改为子进程运行，日志不再串。

**涉及文件**：`web/server.py`、`web/static/index.html`、`web/static/app.js`、`tests/test_phase_d_web_console.py`。

**步骤**：

1. **启动 Token**：`HarnessAppContext.__init__` 中生成 `self.token = secrets.token_urlsafe(32)`。
2. **注入前端**：`_serve_static` 返回 `index.html` 时，把文本中的占位符 `__HARNESS_TOKEN__` 替换为 `ctx.token`。在 `index.html` 的 `<head>` 中加 `<meta name="harness-token" content="__HARNESS_TOKEN__">`。
3. **前端带 Token**：`app.js` 中的 `apiGet` 和 `apiPost` 统一加请求头 `X-Harness-Token: document.querySelector('meta[name=harness-token]').content`。
4. **服务端校验**（新增 `_check_auth()`，`do_POST` 首行调用；`do_GET` 中对 `/api/` 开头且不是 `/api/health` 的请求也调用）：
   - `X-Harness-Token` 必须等于 `ctx.token`（用 `hmac.compare_digest`），否则返回 403；
   - 若有 `Origin` 头，必须是 `http://127.0.0.1:<port>` 或 `http://localhost:<port>`，否则返回 403；
   - POST 的 `Content-Type` 必须以 `application/json` 开头，否则返回 415。
   - 原有 Host 校验保留。
5. **子进程化 `JobRegistry.start_cli_job`**：用
   `subprocess.Popen([sys.executable, "-m", "wqb_harness.pipelines.harness_cli", *argv], stdout=PIPE, stderr=STDOUT, text=True, encoding="utf-8", cwd=<项目根>, env={**os.environ, "PYTHONIOENCODING": "utf-8"})`；
   后台线程逐行读取 stdout，追加到 `record["logs"]`（保留最近 2000 行），结束时写入 returncode。删除 `redirect_stdout`、`redirect_stderr` 和挂 root logger handler 的代码。
6. **进程退出时清理**：在 `main()` 的 `finally` 中，对所有仍在运行的子进程调用 `terminate()`。
7. **测试**：
   - 无 Token 的 POST → 403；Token 错误 → 403；
   - `Origin: http://evil.com` → 403；
   - `Content-Type: text/plain` → 415；
   - Token 正确 → 正常（沿用原有测试，给测试客户端补上 header）；
   - `start_cli_job(["status","--dry-run"])` 能拿到子进程输出且 returncode == 0。

**验收**：全量测试通过；手动用 PowerShell 验证：
```powershell
Invoke-WebRequest -Method POST http://127.0.0.1:8765/api/jobs/run -Body '{}' -ContentType 'application/json'   # 期望 403
```

---

### T02 健壮 HTTP 层（P0）

**目标**：所有平台请求都经过统一客户端，自动处理超时、401 续登、429 限流、5xx、网络断开、长轮询总超时，为无人值守打基础。

**涉及文件**：新建 `core/http_client.py`、`tests/test_http_client.py`；修改 `core/wqb_adapter.py`（全部 `session.get/post/patch/options` 调用）。

**接口规范**（`core/http_client.py`）：

```python
class WQBHttpError(RuntimeError): ...
class WQBRateLimitError(WQBHttpError): ...         # 429 重试耗尽
class WQBQuotaExceededError(WQBHttpError): ...     # 每日额度用尽（按消息关键字判定）
class WQBConcurrencyLimitError(WQBHttpError): ...  # 并发超限（按消息关键字判定）
class WQBPollTimeoutError(WQBHttpError): ...

@dataclass
class RetryPolicy:
    max_attempts: int = 8
    base_delay: float = 2.0
    max_delay: float = 120.0
    connect_timeout: float = 10.0
    read_timeout: float = 60.0

class BrainHttp:
    def __init__(self, session_factory: Callable[[], requests.Session], *,
                 policy: RetryPolicy, cfg: dict, sleep_fn=time.sleep,
                 recorder: Callable[[dict], None] | None = None): ...
    def request(self, method: str, url: str, **kw) -> requests.Response: ...
    def poll(self, url: str, *, max_wait_s: float, done: Callable[[requests.Response], bool]) -> requests.Response: ...
    def reauthenticate(self) -> None: ...
```

**`request` 行为（逐条实现，每条一个测试）**：

1. URL 若是相对路径，拼接 `BRAIN_API_URL`。默认 `timeout=(connect_timeout, read_timeout)`。
2. 401：持有 `self._auth_lock` 调用 `reauthenticate()`（重新调用 `session_factory()`），**只重试 1 次**；仍为 401 → 抛 `WQBAuthError`。
3. 429：有 `Retry-After` 头就按它等待，否则指数退避 `min(max_delay, base_delay * 2**attempt) * random.uniform(0.8, 1.2)`；超过 `max_attempts` → `WQBRateLimitError`。
4. 500/502/503/504、`ConnectionError`、`Timeout`：指数退避重试；超限后抛原异常。
5. 其他 4xx：读取响应文本，匹配配置中的关键字表：
   - `http.quota_exceeded_markers`，默认 `["SIMULATION_LIMIT", "daily limit", "quota"]` → 抛 `WQBQuotaExceededError`；
   - `http.concurrency_markers`，默认 `["CONCURRENT", "concurrent simulation"]` → 抛 `WQBConcurrencyLimitError`；
   - 都不匹配 → `raise_for_status()`。
   > 这些关键字是猜测值。T04 拿到平台真实报错后必须回来修正并补测试。
6. 若设置了 `recorder`，每次请求后回调 `{"method","url","status","headers"(脱敏),"body"(截断 200KB),"ts"}`，供 T04 录制夹具。脱敏规则：删除 `Cookie`、`Set-Cookie`、`Authorization` 头；用正则把邮箱替换为 `***@***`。

**`poll` 行为**：循环 GET；有 `Retry-After` 就 sleep 后继续；`done(resp)` 为真则返回；累计等待超过 `max_wait_s`（配置 `simulation.poll_max_wait_seconds`，默认 1800）→ 抛 `WQBPollTimeoutError`。每次 GET 都走 `request`，因此自动带重试和续登。

**改造 `wqb_adapter.py`**：

- `WQBAdapter.__init__` 新增 `self.http = BrainHttp(session_factory=self._new_authenticated_session, ...)`；
- `_ensure_session` 保留，但所有 `session.get/post/patch/options(...)` 改为 `self.http.request(...)`；
- L792–800 父批次轮询改为 `self.http.poll(location, max_wait_s=..., done=lambda r: "children" in r.json() or r.json().get("status") in {"ERROR","FAIL"})`；
- L817–824 子回测轮询同理（`done` = 响应 JSON 中有 `alpha` 或 `status` 为终态）。
- 轮询超时时：`inflight_batches` **保持 `IN_FLIGHT`**（下次可以恢复），然后抛出异常。
- `ace_lib` 分支先保留不动（T03 会删掉）。

**测试**（用假 Session，不联网）：401 → 续登成功；401 两次 → 抛错；429 带 / 不带 Retry-After；503 三次后成功；超限抛错；额度关键字 → `WQBQuotaExceededError`；poll 超时；recorder 脱敏。`sleep_fn` 注入为记录调用的假函数，测试不能真的 sleep。

**验收**：全量测试通过；`Select-String core\wqb_adapter.py -Pattern 'session\.(get|post|patch|options)\('` 只允许在 `_new_authenticated_session` 中出现。

---

### T03 切断 `D:\打工人` 代码依赖（P0）

**目标**：把旧目录里实际被用到的登录和 HTTP 逻辑复制成本仓库的干净实现。旧目录只允许作为**凭据数据文件**的来源（可配置路径）。

**涉及文件**：新建 `core/brain_api.py`、`core/auth.py`、`tests/test_brain_api.py`、`tests/test_auth.py`；修改 `core/wqb_adapter.py`、`config/settings.yaml`。

**步骤**：

1. **盘点**：运行
   ```powershell
   Select-String wqb_harness\core\wqb_adapter.py -Pattern '_ace_lib\.|_brain_runtime\.|_session_provider_mod\.'
   ```
   得到所有被调用的旧函数（预计包括 `start_session`、`start_simulation`、`multisimulation_progress`、`get_simulation_result_json`、`get_alpha_pnl`、`get_alpha_yearly_stats`、`get_datafields`、`get_operators`、`set_alpha_properties`、`BrainSessionProvider.create_session/complete_biometric/get_session`、ProdCorr 相关函数）。把清单写进本任务的提交说明。
2. **逐个阅读旧实现**（`D:\打工人\brain_runtime.py`、`D:\打工人\.agents\skills\brain-inspectrawtemplate-create-setting\ace_lib.py`、`D:\打工人\tools\workflow_brain_sessions.py`），记录每个函数用的 HTTP 方法、URL、参数、返回结构。**以旧代码为准，不要凭记忆写。**
3. **`core/auth.py`**：
   ```python
   def load_credentials(cfg) -> tuple[str, str]:
       """顺序：环境变量 WQB_EMAIL/WQB_PASSWORD → cfg['auth']['credentials_file']（JSON，
       字段名按旧 user_config.json 实际结构）→ 抛 WQBAuthError。永不打印密码。"""
   def create_session(cfg, *, on_biometric: Callable[[str], None] | None = None,
                      biometric_timeout_s: float = 300, sleep_fn=time.sleep) -> requests.Session:
       """POST /authentication（basic auth）。若平台要求 Persona 生物识别（判定方式照搬旧
       workflow_brain_sessions.py），调用 on_biometric(url) 并轮询完成；超时抛 WQBAuthError。"""
   ```
   配置新增 `auth.credentials_file: "D:\\打工人\\user_config.json"`（仅读取数据，以后用户可以把文件挪走再改这个配置）。
4. **`core/brain_api.py`**：每个旧函数一个同名函数，签名改为 `(http: BrainHttp, ...)`，内部调用 `http.request / http.poll`。返回结构必须与 `wqb_adapter.py` 现有的解析代码兼容（`parse_pnl_payload`、`_parse_alpha_detail_to_sim_result` 等不要改）。
5. **改造 `WQBAdapter`**：删除 `_discover_*`、`_load_module_from_file` 的调用路径以及所有 `if self._ace_lib is not None` 分支，统一调用 `brain_api`。构造函数中的 `brain_runtime_mod / ace_lib_mod / session_provider_mod` 参数保留一个版本但标记弃用（传入时 `warnings.warn`），T21 再删除。`DEFAULT_LEGACY_ROOT` 删除。
6. **测试**：用假 `BrainHttp` 验证每个 `brain_api` 函数发出的 method/URL/body 正确，以及返回值解析正确。
7. **断开验证**（手动，不消耗额度）：
   ```powershell
   $env:WQB_LEGACY_ROOT="D:\不存在的目录"
   .\.venv\Scripts\python.exe -m pytest -q wqb_harness/tests/
   .\.venv\Scripts\python.exe -m wqb_harness.pipelines.harness_cli status --dry-run --region USA
   ```

**验收**：`Select-String -Path wqb_harness\**\*.py -Pattern 'brain_runtime|ace_lib|workflow_brain_sessions'` 只出现在注释或弃用警告中；全量测试通过。

---

### T04 🔴 冒烟实盘 + 录制夹具（P0）

> **开始前必须问用户**："将消耗 4 次回测 + 1 次 ProdCorr 查询，是否授权？"得到"是"才能执行步骤 3。

**目标**：第一次在真实平台上跑通全链路，并把真实响应录下来，作为之后所有离线回放测试的依据。

**涉及文件**：新建 `scripts/smoke_live.py`、`wqb_harness/tests/fixtures/live/`、`wqb_harness/tests/test_live_replay.py`；修改 `pyproject.toml`（注册 `live` marker）。

**步骤**：

1. 在 `pyproject.toml` 的 `[tool.pytest.ini_options]` 中加入 `markers = ["live: hits real WQB API, skipped by default"]` 和 `addopts = "-m 'not live'"`。
2. 编写 `scripts/smoke_live.py`：
   - 必须带参数 `--i-understand-this-uses-quota`，否则直接退出；
   - 使用生产库 `wqb_state.db`；`BrainHttp(recorder=...)` 把每次请求写到 `tests/fixtures/live/<YYYYmmdd_HHMMSS>/NNN_<method>_<path摘要>.json`；
   - 流程（每步打印 ✅/❌ 和耗时）：
     1. 登录；
     2. `refresh_sim_options()`；
     3. `sync_os_alphas("USA")`；
     4. 一批 Exact-4 回测（USA / D1 / TOP3000 / SUBINDUSTRY / decay 0 / truncation 0.08），表达式：
        `rank(-ts_delta(close, 5))`、`rank(-ts_delta(close, 10))`、`rank(ts_mean(volume, 20) / volume)`、`rank(-returns)`；
     5. 校验 4 条都有 `alpha_id`、`sharpe`、`checks`、PnL（≥ 500 天）、年度统计；
     6. 对 Sharpe 最高的一条计算本地自相关和 ΔSharpe（T05 完成前用 `compute_portfolio_marginal_sharpe`）；
     7. 对同一条调用 `check_prod_correlation`（受 300 秒锁约束）；
     8. **不标蓝**。
   - 结束时把报告写到 `reports/smoke_live_<ts>.md`。
3. 🔴 用户授权后运行：
   ```powershell
   .\.venv\Scripts\python.exe scripts\smoke_live.py --i-understand-this-uses-quota
   ```
4. **人工核对录制结果**（AI 读取夹具文件逐项比对），把差异写进进度表备注：
   - 父批次轮询响应的真实结构（`children` 字段名、状态字段）；
   - 子回测响应中的 `alpha` 字段；
   - `checks` 列表每项的字段：**特别确认是否有 `name / result / limit / value`**（T07 依赖这一点）；
   - PnL 和年度统计的结构；
   - 任何 4xx 报错的原文（用于修正 T02 的关键字表）。
5. 编写 `test_live_replay.py`（不联网）：用录下来的夹具构造假 `BrainHttp`，重放第 4 步，断言解析结果和当时记录的一致。
6. 根据第 4 步的差异修正 `wqb_adapter / brain_api / http_client`，再跑全量测试。

**验收**：冒烟报告全部 ✅；回放测试通过；夹具中没有明文邮箱或 Cookie（`Select-String -Path wqb_harness\tests\fixtures\live -Pattern '@[a-z0-9.-]+\.(com|cn)'` 无结果）。

---

### T05 组合打分函数（P1）

**目标**：实现全系统唯一的价值标尺 `portfolio_score`，而且要快：基线组合只算一次，每个候选 O(T)。

**涉及文件**：新建 `core/portfolio_score.py`、`tests/test_portfolio_score.py`；修改 `core/storage.py`（新增列、新增 `get_all_os_pnls`）、`config/settings.yaml`。

**配置**（新增）：

```yaml
portfolio_objective:
  scope: "all_regions"          # all_regions | same_region —— 🔴 用户确认
  rolling_years: 4
  min_overlap_days: 250         # 候选与组合的重叠交易日少于此值则不打分（score=None）
  decay_multiplier: 0.5         # 近 2 年衰减时得分乘数
  corr_soft: 0.50               # 与组合内单条最大相关性超过此值开始折扣
  corr_hard: 0.70               # 达到此值时得分乘数降为 0
  min_delta_for_promising: 0.0  # ΔSharpe > 此值才可能标 PROMISING（T04 后校准）
  min_delta_for_review: 0.01    # 终审进入待确认页的最低 ΔSharpe（T04 后校准）
  score_version: "v1"
```

**接口**：

```python
@dataclass(frozen=True)
class ScoreResult:
    delta_sharpe: float | None
    base_sharpe: float | None
    combined_sharpe: float | None
    max_corr: float | None
    max_corr_alpha_id: str | None
    overlap_days: int
    recent_decay: bool
    score: float | None          # 最终得分；无法计算为 None
    version: str

class PortfolioBaseline:
    @classmethod
    def from_storage(cls, storage: StorageManager, cfg: dict, *, region: str) -> "PortfolioBaseline": ...
    def __init__(self, os_pnls: dict[str, dict[str, float]], cfg: dict): ...
    def score(self, cand_pnl: dict[str, float], *, yearly_stats: list[dict] | None,
              sharpe: float | None, turnover: float | None, expr: str) -> ScoreResult: ...
```

**计算规则**（必须与 `compute_portfolio_marginal_sharpe` 保持口径一致；先写一个测试，保证同样输入下 `delta_sharpe` 与旧函数误差 < 1e-9）：

1. 构造函数中：把每条 OS 的累计 PnL 用 `.diff()` 转为日收益，截取最近 `rolling_years` 年，除以各自标准差（ddof=1），外连接成 DataFrame。`scope == all_regions` 时缺失值填 0（各区域节假日不同），`same_region` 时只取同区域。缓存 `self._sum = df.sum(axis=1)`、`self._n = df.shape[1]`、`self._base = self._sum / self._n`、`self._base_sharpe`。
2. `score()` 中：候选同样转换、标准化 → 与 `self._base.index` 对齐（候选缺失日填 0）→ `combined = (self._sum + cand) / (self._n + 1)` → 年化 Sharpe = `sqrt(252) * mean / std`。
3. `max_corr`：候选与每条标准化 OS 序列的皮尔逊相关系数取最大值（可以复用 `compute_local_self_corr_stats`）。
4. `recent_decay`：调用 `gates.evaluate_complexity_and_recent_decay(...)["recent_2y_decay"]`。
5. 得分：
   ```text
   若 delta 为 None 或 overlap_days < min_overlap_days：score = None
   若 delta <= 0：score = delta
   否则：
     m_decay = decay_multiplier if recent_decay else 1.0
     m_corr  = 1.0 if max_corr <= corr_soft
               else max(0.0, (corr_hard - max_corr) / (corr_hard - corr_soft))
     score   = delta * m_decay * m_corr
   ```
6. OS 为空（新账号）时：`base_sharpe = None`，`delta = 候选自身的 Sharpe`，`max_corr = 0`。

**存储改动**：

- `alphas_record` 新增列（幂等迁移）：`portfolio_delta_sharpe REAL`、`portfolio_score REAL`、`portfolio_max_corr REAL`、`score_version TEXT`、`scored_at TIMESTAMP`；新增索引 `idx_alphas_score ON alphas_record(region, portfolio_score)`。
- 新增方法 `get_all_os_pnls() -> dict[str, dict[str, float]]`、`update_alpha_score(alpha_id, result: ScoreResult)`。

**测试**：与旧函数一致性；候选和组合完全相同 → delta ≤ 0；不相关的正 Sharpe 候选 → delta > 0；decay 乘数生效；相关性超过 corr_hard → score = 0；重叠不足 → None；OS 为空；1000 个候选 × 40 条 OS 打分耗时 < 2 秒（标 `@pytest.mark.slow` 可选）。

**验收**：全量测试通过。

---

### T06 全流程接入组合打分（P1）

**目标**：每条回测结束立即打分入库；增强、优化、终审都按 `portfolio_score` 排序和门控。

**涉及文件**：`pipelines/enhancer.py`、`pipelines/symptom_optimizer.py`、`pipelines/final_auditor.py`、`pipelines/harness_cli.py`、`web/server.py`、`core/storage.py`，以及对应测试。

**步骤**：

1. **回测即打分**：在 `enhancer._submit_candidates_exact4`（L279 的 `record_sim_result` 之后），以及 `symptom_optimizer.ingest_optimize`、`final_auditor` 中记录 tier9 变体的地方，统一调用新的辅助函数
   `score_and_store(storage, baseline, sim, expr) -> ScoreResult`（放在 `core/portfolio_score.py`）。
   `PortfolioBaseline` 在每个流水线 `run()` 开头构造一次，作为参数传下去；不要每条候选重新构造。
2. **PROMISING 判定**（`enhancer` L266–277）改为：
   官方硬门槛全部通过（T07 前沿用原逻辑 `fail_ra_count == 0` 加 margin 条件）**且** `score is not None and score > min_delta_for_promising`。不再要求 Sharpe ≥ tier3 门槛。
3. **层间剪枝**（`_filter_and_prune_tier`）：保留 `is_dead_or_invalid_alpha` 和 `multichannel_decay_prune`，但在调用剪枝之前按 `portfolio_score` 降序排序（None 排最后）；`pruning_channels` 配置中新增可选通道 `"portfolio_score"`，并在 `_get_channel_metric` 中支持它，然后把它设为第一通道。tier 阈值改为**宽松预筛**（只排除明显无效的，如 Sharpe < 0.3），实际取舍交给得分排序。
4. **早停**：`_count_promising` 改为统计 `portfolio_score > min_delta_for_promising` 的条数。
5. **选母本**（`symptom_optimizer._select_parent_alpha`）：在满足 `min_parent_sharpe` 的前提下，按 `portfolio_score` 降序选择；新增配置 `symptom_optimizer.parent_rank_by: "portfolio_score"`（可选值 `"sharpe"` 保留旧行为）。
6. **终审**（`final_auditor.run`）：
   - Stage 4.1 读取库中已有得分；若 `score_version` 不是当前版本或为空，则重新计算；
   - 新增门控：`portfolio_delta_sharpe < min_delta_for_review` → `REJECTED`，原因写 `LOW_PORTFOLIO_DELTA`；
   - 存活者按得分降序进入 Stage 4.2；
   - 报表和 CSV 第一列改为 `portfolio_score`。
7. **Web**：`build_overview` 中 alphas 的排序改为 `ORDER BY COALESCE(portfolio_score,-999) DESC`，表格新增"ΔSharpe / 得分"两列；`prepare-audit` 的 `skip_prod_corr` 默认值改为 `False`（实盘终审必须查 ProdCorr）。
8. **重新打分命令**：新增 `harness_cli rescore --region USA [--all]`，用于 OS 组合变化后批量重算（T08 的 Planner 会定时调用）。
9. **测试**：修改原有测试中依赖"按 Sharpe 排序"的断言；新增测试：Sharpe 高但与组合高度相关的候选，排在 Sharpe 较低但不相关的候选之后。

**验收**：全量测试通过；`harness_cli enhance --dry-run ...` 跑完后，库中新记录的 `portfolio_score` 非空比例 > 90%。

---

### T07 官方阈值统一（P1，依赖 T04 确认 `checks` 结构）

**目标**：硬门槛以平台在每次回测中返回的 `checks`（含 limit）为准，不再手写一套可能过时的数字。

**涉及文件**：`core/gates.py`、`core/optimization_guard.py`、`core/storage.py`（新表）、`config/settings.yaml`。

**步骤**：

1. 新表 `official_check_limits(region, delay, universe, check_name, limit_value, last_seen_at, PRIMARY KEY(region, delay, universe, check_name))`。每次 `record_sim_result` 时，从 `checks` 中提取 `name / limit` 并 upsert。
2. `gates.py` 新增 `passes_official_checks(checks) -> tuple[bool, list[str]]`：任一项 `result == "FAIL"` 即不通过；`PENDING` 类（如自相关、生产相关）不算失败，交给后续阶段。
3. 新增 `get_official_limit(storage, region, delay, universe, name, fallback)`；以下位置改用它：
   - `max_turnover`：硬拦截上限改为官方 `HIGH_TURNOVER` 的 limit；`soft_turnover_hint` 保留；
   - `optimization_guard` 中 Stage A 门槛（1.40/0.90）改为 `官方 LOW_SHARPE limit × stage_a_sharpe_mult` 和 `官方 LOW_FITNESS limit × stage_a_fitness_mult`，两个乘数配置默认 `1.0`；
   - `funnel_gates.step1_min_abs_sharpe`：保留，但注释注明"内部预筛，非官方"。
4. `settings.yaml` 中每个阈值的注释标明 `[官方]` 或 `[内部更严：原因…]`。
5. 把官方 limit 暴露到 Web 概览（只读展示）。
6. **测试**：用 T04 录制的 `checks` 构造数据，验证 limit 入库、gate 判定正确；库里没有 limit 时使用 fallback。

**验收**：全量测试通过；`Select-String config\settings.yaml -Pattern '0\.40|1\.40'` 的结果都带 `[内部]` 注释或已删除。

---

### T08 任务队列 + 守护进程（P1）

**目标**：所有挖掘动作由常驻进程自动调度，持续运行，崩溃后可恢复，并且可以一键停止。

**涉及文件**：新建 `pipelines/scheduler.py`、`pipelines/planner.py`、`pipelines/jobs.py`、`tests/test_scheduler.py`、`tests/test_planner.py`、根目录 `start_daemon.bat`；修改 `core/storage.py`、`pipelines/harness_cli.py`、`web/server.py`。

**数据表**（加入 `_SCHEMA_SQL`）：

```sql
CREATE TABLE IF NOT EXISTS job_queue (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    job_type TEXT NOT NULL,            -- 见下方 JOB_TYPES
    pool TEXT NOT NULL,                -- sim | llm | misc
    payload_json TEXT NOT NULL,
    priority INTEGER NOT NULL DEFAULT 50,   -- 越大越先
    status TEXT NOT NULL DEFAULT 'PENDING', -- PENDING|RUNNING|DONE|FAILED|CANCELLED
    attempts INTEGER NOT NULL DEFAULT 0,
    max_attempts INTEGER NOT NULL DEFAULT 3,
    not_before TIMESTAMP,              -- 延迟执行 / 退避
    dedup_key TEXT,                    -- 相同 key 且未结束的任务只允许一条
    worker_id TEXT,
    heartbeat_at TIMESTAMP,
    result_json TEXT,
    error TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    started_at TIMESTAMP,
    finished_at TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_job_claim ON job_queue(pool, status, priority DESC, id);
CREATE UNIQUE INDEX IF NOT EXISTS idx_job_dedup ON job_queue(dedup_key) WHERE dedup_key IS NOT NULL AND status IN ('PENDING','RUNNING');
CREATE TABLE IF NOT EXISTS daemon_state (key TEXT PRIMARY KEY, value TEXT, updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP);
```

**任务类型**（`pipelines/jobs.py` 中定义 `JOB_TYPES: dict[str, JobSpec]`，每个 handler 都是对现有流水线类的薄封装）：

| job_type | pool | handler 调用 | 典型 payload |
|---|---|---|---|
| `seed_gen` | llm | `SeedGeneratorPipeline` 出题 → T11 自动作答 → ingest | region, delay, universe, dataset, max_field_batches |
| `enhance` | sim | `TieredEnhancerPipeline.run` | region, delay, universe, dataset, max_sims(默认 8) |
| `optimize` | sim | `prepare_optimize` → T11 作答 → `ingest_optimize` | region, dataset, slots, max_sims |
| `audit` | sim | `FinalAuditorPipeline.run`（不跳过 ProdCorr） | region, dataset, max_sims |
| `distill` | llm | `prepare_distill` → 作答 → `ingest_distill` | region |
| `sync_os` | misc | `adapter.sync_os_alphas` → `rescore` | region 或 "ALL" |
| `radar` | misc | 分散化雷达（T16；T16 前用现有 `AccountRadarPipeline`） | — |
| `probe_fields` | sim | `field_prober` | 同现有 CLI |
| `backup` | misc | `backup_sqlite` | — |

**Scheduler（`scheduler.py`）**：

```python
class Scheduler:
    def __init__(self, storage, cfg, *, adapter_factory, llm_factory, stop_file: Path): ...
    def enqueue(self, job_type, payload, *, priority=50, dedup_key=None, not_before=None) -> int | None
    def claim(self, pool: str, worker_id: str) -> dict | None
        # 单条 SQL 原子领取：
        # UPDATE job_queue SET status='RUNNING', worker_id=?, started_at=CURRENT_TIMESTAMP,
        #        heartbeat_at=CURRENT_TIMESTAMP, attempts=attempts+1
        # WHERE id = (SELECT id FROM job_queue WHERE pool=? AND status='PENDING'
        #             AND (not_before IS NULL OR not_before<=CURRENT_TIMESTAMP)
        #             ORDER BY priority DESC, id LIMIT 1)
        # RETURNING *;
    def complete(self, job_id, result: dict) -> None
    def fail(self, job_id, error: str) -> None
        # attempts < max_attempts → status=PENDING, not_before = now + 60*2**attempts 秒；否则 FAILED
    def recover_stale(self, stale_after_s: int = 900) -> int
        # 心跳超时的 RUNNING → PENDING（回测有 inflight 恢复，不会重复扣额度）
    def run_forever(self) -> None
```

**`run_forever` 逻辑**：

1. 用文件锁 `data/daemon.lock` 保证单实例（复用 `wqb_adapter._os_file_lock` 的实现思路，非阻塞获取，失败则退出并提示"已有实例在运行"）。
2. 启动时调用 `recover_stale()`。
3. 启动 worker 线程：sim × `simulation.max_concurrent_batches`（T09 之前固定为 1）、llm × 1、misc × 1。
4. 每个 worker 循环：
   - 若 `stop_file` 存在 → 不再领取新任务，等当前任务结束后退出；
   - `claim` → 执行 handler（每 30 秒在独立线程中更新 `heartbeat_at`）→ `complete / fail`；
   - 没有任务时 sleep 5 秒。
5. 主线程每 `daemon.planner_interval_s`（默认 30）秒调用一次 `Planner.tick()`。
6. 捕获 `WQBQuotaExceededError` → 通知 QuotaGuard 标记今日额度用尽（T10）；捕获 `WQBAuthError` 且需要生物识别 → 暂停 sim 池，发通知（T13），每 5 分钟重试一次。
7. Ctrl+C / SIGTERM → 等同于创建 stop_file。

**Planner（`planner.py`）规则**（每条规则都要有单元测试）：

```text
tick():
  若 stop_file 存在 或 QuotaGuard.exhausted_today()：只处理 misc 类任务
  [每日] 距上次 sync_os 超过 daemon.os_sync_interval_h(默认 24) → enqueue sync_os（priority 100，dedup "sync_os"）
  [每日] backup（priority 90，dedup "backup:<日期>"）
  [每日] distill（priority 20，dedup "distill:<日期>"）
  [每 6h] radar
  目标 (region, delay, universe, dataset) = Radar.next_targets()（T16 前取配置 daemon.default_targets 列表，轮询）
  sim 池补货：当 PENDING+RUNNING 的 sim 任务数 < max_concurrent_batches * 2 时，按顺序尝试：
     1. 有 ≥4 条已打分、未终审、score > min_delta_for_review 的候选 → enqueue audit（priority 80，dedup "audit:<region>:<ds>"）
     2. 有满足条件的母本（score 排名靠前、优化轮次 < max_rounds_per_parent）→ enqueue optimize（priority 70，dedup "opt:<parent_id>"）
     3. 该目标待探索种子 ≥ 4 → enqueue enhance（priority 60，dedup "enh:<region>:<ds>"）
  llm 池补货：目标待探索种子 < daemon.min_pending_seeds(默认 40) 且没有 PENDING/RUNNING 的 seed_gen → enqueue seed_gen（priority 50，dedup "seed:<region>:<ds>"）
```

**CLI 与 Web**：

- `harness_cli daemon [--dry-run] [--once]`：`--once` 只执行一次 tick，并把领到的任务各跑一遍后退出（供测试使用）；实盘（不带 `--dry-run`）必须同时满足 `quota.daily_sim_limit > 0`，否则拒绝启动。
- `harness_cli daemon-stop`：创建 stop_file。`harness_cli queue [--status PENDING]`：列出队列。
- Web 新增"守护进程"面板：状态（读 `daemon_state` 心跳）、队列统计、"停止"按钮（创建 stop_file）、"恢复"按钮（删除 stop_file）。
- `start_daemon.bat`：
  ```bat
  @echo off
  chcp 65001 >nul
  cd /d "%~dp0"
  :loop
  ".\.venv\Scripts\python.exe" -m wqb_harness.pipelines.harness_cli daemon
  if exist "wqb_harness\data\STOP" goto end
  timeout /t 30 >nul
  goto loop
  :end
  ```

**测试**：原子领取（两个线程并发 claim 同一条任务，只有一个成功）、dedup、失败退避、心跳超时恢复、stop_file 生效、各条 Planner 规则、`daemon --dry-run --once` 端到端。

**验收**：
```powershell
.\.venv\Scripts\python.exe -m wqb_harness.pipelines.harness_cli daemon --dry-run --once
.\.venv\Scripts\python.exe -m wqb_harness.pipelines.harness_cli queue
```
队列中能看到 DONE 状态的 enhance 或 seed_gen 任务；全量测试通过。

---

### T09 并发回测（P1）

**目标**：同时在跑的回测批数始终等于平台上限。

**涉及文件**：`core/wqb_adapter.py`、`core/http_client.py`、`pipelines/scheduler.py`、`config/settings.yaml`。

**步骤**：

1. **线程安全的会话**：`requests.Session` 不保证线程安全。`BrainHttp` 改为每个线程一个 Session（`threading.local()`）；登录只做一次，新线程从主 Session **复制 cookies**；某个线程遇到 401 时，在全局锁内重新登录并更新"主 cookies 版本号"，其他线程发现版本号变化后刷新自己的 cookies。
2. **并发槽位**：`core/http_client.py` 新增
   ```python
   class SimSlotPool:
       def __init__(self, initial: int, minimum: int = 1): ...
       @contextmanager
       def slot(self): ...                 # 获取/释放
       def shrink(self, reason: str): ...   # 收到 WQBConcurrencyLimitError 时 -1（不低于 minimum），记录日志
   ```
   `submit_multi_simulation` 中，**从 POST 开始到所有子回测完成**的整个过程都包在 `with pool.slot():` 内；拉 PnL 和年度统计放在槽位**之外**（不占回测并发）。
3. **POST 遇到并发超限**：释放槽位 → `pool.shrink()` → 等待 30 秒重试（不算失败、不扣预算）。
4. Scheduler 的 sim worker 数 = `simulation.max_concurrent_batches`，所有 worker 共享同一个 `SimSlotPool`。
5. **DB 并发**：`StorageManager._connect` 中加 `PRAGMA busy_timeout=30000`；写操作若遇到 `database is locked`，重试 3 次。
6. **测试**：假 HTTP 模拟"同时最多 2 个"的服务端，3 个 worker 跑 6 批 → 断言同时在跑的批数 ≤ 2 且全部完成；模拟并发超限 → 槽位收缩；多线程 401 → 只重新登录 1 次。

**验收**：全量测试通过；dry-run 守护进程日志中能看到多个批次的时间段重叠。

---

### T10 每日额度账本（P1）🔴

**目标**：把"每条命令一个预算"改为"每日总额度"，用到最后一批自动停，第二天自动恢复。

**涉及文件**：新建 `core/quota.py`、`tests/test_quota.py`；修改 `core/storage.py`、`pipelines/enhancer.py`（`SimBudgetTracker`）、`pipelines/scheduler.py`、`pipelines/planner.py`。

**数据表**：

```sql
CREATE TABLE IF NOT EXISTS quota_ledger (
    quota_date TEXT PRIMARY KEY,          -- 按 reset_timezone 计算的日期 YYYY-MM-DD
    sims_reserved INTEGER NOT NULL DEFAULT 0,
    sims_spent INTEGER NOT NULL DEFAULT 0,
    exhausted INTEGER NOT NULL DEFAULT 0,
    exhausted_reason TEXT,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
```

**接口**（`core/quota.py`）：

```python
class QuotaGuard:
    def __init__(self, storage, cfg, *, now_fn=datetime.now): ...
    def today(self) -> str                                   # 用 zoneinfo 按 reset_timezone 计算
    def try_reserve(self, n: int = 4) -> bool                # 原子：spent+reserved+n <= limit 才成功
    def commit(self, n: int = 4) -> None                     # 预约转为已花费（POST 成功后调用）
    def release(self, n: int = 4) -> None                    # POST 失败时归还
    def mark_exhausted(self, reason: str) -> None
    def exhausted_today(self) -> bool
    def remaining_today(self) -> int
```

原子性实现：在单个事务内执行 `BEGIN IMMEDIATE` → 读当日行（没有则插入）→ 判断 → 更新 → `COMMIT`。

**接入**：

1. `SimBudgetTracker` 新增可选参数 `quota: QuotaGuard | None`；`can_spend` 在原逻辑之外再调用 `quota.try_reserve(n)`；`spend` 调用 `quota.commit(n)`。原有的"单任务 max_sims"保留，作为单个任务的上限。
2. `submit_multi_simulation` 的 POST 失败（非 2xx 或抛异常）时，由调用方 `release(4)`。**在途恢复（只 GET 不重投）不重复扣额度。**
3. 捕获 `WQBQuotaExceededError` → `mark_exhausted("platform")`。
4. Planner：`exhausted_today()` 为真时不再补充 sim 任务；Web 显示"今日已用 x / 上限 y"。
5. 配置：
   ```yaml
   quota:
     daily_sim_limit: 0          # 🔴 用户提供；0 表示未设置，实盘守护进程拒绝启动
     reset_timezone: "UTC"       # 🔴 用户确认平台按哪个时区重置
     reserve_ratio_for_audit: 0.15   # 每日额度中预留给终审与优化的比例，探索类任务不能占用
   ```
   预留规则：`enhance / probe_fields` 只能使用 `limit × (1 − reserve_ratio)`；`audit / optimize` 可以用满。
6. **测试**：跨日重置（注入 `now_fn`）、并发预约不超额、release、预留比例、平台报额度用尽。

**验收**：全量测试通过；dry-run 下把 `daily_sim_limit` 设为 16，守护进程跑完 16 条后停止领取 sim 任务，日志显示"今日额度已用完"。

---

### T11 AI 环节全自动（P1）

**目标**：出种子、症状优化、经验沉淀、终审辩论都由程序直接调用 AI 完成；信箱模式降级为失败时的备用路径。

**涉及文件**：新建 `pipelines/auto_task_runner.py`、`tests/test_auto_task_runner.py`；修改 `core/llm_client.py`（如有必要）、`core/prompts.py`、`pipelines/jobs.py`、`config/settings.yaml`。

**接口**：

```python
class AutoTaskRunner:
    def __init__(self, exchange: TaskExchange, llm: BaseLLMClient, cfg): ...
    def solve(self, task_path: Path) -> Path:
        """读取任务信封 → 构造提示词（信封中的 instructions + context + output_schema）
        → 调用 llm.generate_structured → 写入 expected_result_path → 用
        exchange.load_and_validate_result 校验。
        校验失败：把错误列表附到提示词末尾（"上次输出的错误：…请修正"）重试，最多
        llm.max_retries 次。仍失败则抛 AutoSolveError，任务文件保留在信箱中。"""
```

**步骤**：

1. 先读 `core/task_exchange.py`、`core/llm_client.py`、`core/prompts.py`，弄清信封结构和现有的 `generate_structured` 签名，在此基础上实现，不要另起一套。
2. 按任务类型选择 profile：`seed_generation → bare_signal_instant`，`final_audit → review_reasoning`，其余 → `review_reasoning`。
3. `harness.mode` 新增取值 `"auto_llm"`（守护进程默认使用）。在 jobs 的 handler 中：`prepare_*` 写出信封 → `runner.solve()` → 调用对应的 `ingest_*`。
4. `AutoSolveError` → 任务记为 FAILED（会自动退避重试）；同一类型连续失败 3 次 → 发通知（T13）"AI 自动作答连续失败，请检查 LLM 配置；可以在信箱中手动完成"。
5. `antigravity_cli` provider：确认 `build_cli_command` 生成的命令可以在无交互的情况下运行（`--print` 等参数）；在测试中用假的子进程验证命令行参数。
6. **测试**：`MockLLMClient` 第一次返回非法 JSON、第二次返回合法 JSON → 成功；连续非法 → 抛错，且信封仍在；四种任务类型都能端到端跑通（dry-run）。

**验收**：`harness_cli daemon --dry-run --once`（`llm.provider: mock`）能自动完成 seed_gen → enhance 全程，信箱中没有遗留任务。

---

### T12 人工确认页（P1）

**目标**：用户唯一需要操作的界面：批量审阅、通过（自动标蓝）、拒绝（理由回写知识库）。

**涉及文件**：`web/server.py`、`web/static/index.html`、`web/static/app.js`、`web/static/styles.css`、`core/storage.py`、`tests/test_phase_d_web_console.py`。

**状态机**（同时写入 §6.3）：终审通过的候选状态设为 `PENDING_REVIEW` → 用户操作后变为 `APPROVED`（已标蓝）或 `REJECTED_BY_USER`。

**数据表**：

```sql
CREATE TABLE IF NOT EXISTS review_decisions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    alpha_id TEXT NOT NULL,
    decision TEXT NOT NULL,      -- APPROVED | REJECTED_BY_USER
    reason TEXT,
    decided_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
```

**步骤**：

1. `final_auditor`：原先"通过即标蓝"的逻辑改为"通过 → `PENDING_REVIEW`"，不再自动标蓝。
2. 新 API（都需要 T01 的 Token）：
   - `GET /api/review/list?region=` → 返回 `PENDING_REVIEW` 列表，按 `portfolio_score` 降序；字段包括：alpha_id、表达式、region/dataset、Sharpe、Fitness、换手、margin、ΔSharpe、得分、max_corr、ProdCorr、近 2 年衰减、AI 正反方意见摘要（从终审报告或 audit 结果中取）、平台链接 `https://platform.worldquantbrain.com/alpha/<alpha_id>`；
   - `POST /api/review/decide` `{"items":[{"alpha_id":"..","decision":"APPROVED|REJECTED_BY_USER","reason":".."}], "dry_run": false}`：
     - APPROVED → `adapter.mark_alpha_blue(id, desc)`，成功后更新状态和决策表；单条失败不影响其他条，结果逐条返回；
     - REJECTED_BY_USER → 更新状态和决策表，并把理由追加到 `kb/memory/rejections/<YYYY-MM>.md`（格式：日期、alpha_id、表达式、理由）。
3. 前端新增**第一个标签页"待确认"**：表格支持多选；顶部有"全部通过 / 全部拒绝 / 通过所选 / 拒绝所选"按钮；拒绝时弹出输入框填写理由（可留空）；顶部显示待确认数量徽标。
4. 待确认积压超过 `review.max_pending`（默认 30）→ 发通知提醒用户处理。
5. **用户在官网提交之后**：T08 每日的 `sync_os` 会同步到新的 OS 并触发 `rescore`，无需人工操作。可选：在待确认页加"我已提交，立即同步"按钮（入队一个 priority 100 的 `sync_os`）。
6. **测试**：批量决定、单条标蓝失败、dry_run 不调用平台、拒绝理由写入文件。

**验收**：dry-run 下完整走一遍：守护进程产出 `PENDING_REVIEW` → 网页批量通过 → 状态变为 `APPROVED`。

---

### T13 通知（P2）

**目标**：需要人介入的事件主动推送给用户。

**涉及文件**：新建 `core/notifier.py`、`tests/test_notifier.py`；在 scheduler、planner、review 中调用。

**接口**：`notify(event: str, title: str, body: str, *, level="info", dedup_window_s=3600)`。

- 所有通知写入新表 `notifications(id, event, level, title, body, created_at, read_at)`，Web 右上角显示铃铛和未读数；
- 若设置了环境变量 `WQB_NOTIFY_WEBHOOK`：POST JSON `{"msgtype":"text","text":{"content": "<title>\n<body>"}}`（企业微信/钉钉兼容格式；飞书等其他格式通过 `notify.webhook_format` 配置切换），超时 10 秒，失败只记日志不抛出；
- 同一 `event` 在 `dedup_window_s` 内只推送一次。

**事件清单**：`review_pending`（新增待确认且距上次推送 ≥ 1 小时）、`review_backlog`、`quota_exhausted`、`auth_biometric_required`（附 URL）、`auth_failed`、`daemon_crashed`、`llm_auto_failed`、`job_failed_permanently`、`disk_low`（T20）。

**验收**：测试通过；dry-run 下产生待确认后，网页铃铛出现通知。

---

### T14 漏斗与 ROI 看板（P2）

**目标**：量化"每次回测换来多少组合 ΔSharpe"，作为 T16/T18 的决策依据。

**涉及文件**：新建 `pipelines/metrics.py`、`tests/test_metrics.py`；修改 `web/server.py`、前端、`harness_cli.py`。

**步骤**：

1. 不新增事件表，直接从现有表 SQL 聚合（`alphas_record`、`optimization_runs`、`quota_ledger`、`review_decisions`）。为每个指标写一个函数，返回 list[dict]：
   - `daily_funnel(days=30)`：每日 回测数 / 有结果数 / PROMISING 数 / 进入待确认数 / APPROVED 数 / APPROVED 的 ΔSharpe 之和；
   - `roi_per_100_sims(days)`：APPROVED 的 ΔSharpe 之和 ÷ 回测数 × 100；
   - `by_dataset(days)`、`by_tier(days)`：回测数、PROMISING 率、平均得分；
   - `by_tactic(days)`：`optimization_runs` 中按 `tactic_signature` 统计：次数、Delta Gate 通过率、平均 ΔSharpe；
   - `by_template(days)`：在 `alphas_record` 中新增可空列 `template_id`（enhancer 展开模板时写入模板名），然后按模板统计。
2. CLI：`harness_cli metrics [--days 30] [--json]`。
3. Web：新增标签页"看板"，用纯 HTML 表格加简单的内联 SVG 折线（每日回测数、每日 ΔSharpe），不引入图表库。
4. **测试**：构造固定数据，断言每个聚合结果正确。

**验收**：测试通过；dry-run 跑一段时间后，看板有数据。

---

### T15 防过拟合（P2）

**目标**：回测量拉满后，控制"试了很多次碰巧挑出好结果"的偏差。

**涉及文件**：新建 `core/overfit.py`、`tests/test_overfit.py`；修改 `core/storage.py`、`pipelines/enhancer.py`、`pipelines/symptom_optimizer.py`、`pipelines/final_auditor.py`。

**步骤**：

1. **家族（family）**：`alphas_record` 新增列 `family_id TEXT`。规则：种子（tier0）的 family_id = `"seed:<seed_id>"`；其他记录继承父记录（通过 `parent_alpha_id` 或 `seed_id` 查找）的 family_id。写入位置在 `record_sim_result`。对历史数据提供一次性回填命令 `harness_cli backfill-family`。
2. **家族变体上限**：配置 `anti_overfit_and_dedup.max_variants_per_family: 48`；enhancer 和 optimizer 在批前过滤掉已达上限家族的候选（与 MD5 去重放在同一位置）。
3. **Deflated Sharpe Ratio（DSR）**，只用标准库 `statistics.NormalDist` 实现：
   ```text
   输入：候选日收益序列 r（长度 T），家族内所有试验的 Sharpe 列表 S（日频，未年化），试验次数 N = len(S)
   SR   = mean(r) / std(r)                         （日频）
   γ3   = 偏度（skew），γ4 = 峰度（非超额，正态分布为 3）
   σ_S  = std(S)（N < 2 时取 0.5/sqrt(252)）
   e = 2.718281828…，g = 0.5772156649（欧拉常数）
   SR0  = σ_S * ((1-g) * Φ⁻¹(1 - 1/N) + g * Φ⁻¹(1 - 1/(N*e)))      （N = 1 时 SR0 = 0）
   DSR  = Φ( (SR - SR0) * sqrt(T-1) / sqrt(1 - γ3*SR + (γ4-1)/4 * SR²) )
   ```
   函数签名：`deflated_sharpe(daily_returns: list[float], trial_sharpes: list[float]) -> float`。
4. **终审门控**：新增 `overfit.min_dsr: 0.90`（可配置）；`DSR < min_dsr` → REJECTED，原因写 `LOW_DSR`；DSR 写入报告和待确认页。
5. **稳健性**：终审时检查 `checks` 中的 `LOW_SUB_UNIVERSE_SHARPE` 以及近 2 年 Sharpe（已有）；可选的"换中性化复测"放在 Stage 4.2 的 Exact-4 批里（配置 `overfit.neutralization_swap_test: false`，默认关闭，因为要消耗额度）。
6. **测试**：DSR 用已知数值验证（N=1 时 DSR ≈ PSR；N 增大 → DSR 单调下降）；家族继承正确；上限过滤生效。

**验收**：测试通过；终审报告中出现 DSR 列。

---

### T16 分散化雷达驱动选题（P2）

**目标**：根据"现有组合缺什么方向"以及历史投入产出，自动决定下一步挖哪个 (region, delay, universe, dataset)。

**涉及文件**：新建 `pipelines/diversification_radar.py`、`tests/test_diversification_radar.py`；修改 `pipelines/planner.py`。

**步骤**：

1. **组合构成**：根据 `submitted_field_usage` 关联 `datafields_cache`，得到 OS 组合在 (region, dataset) 上的条数分布。
2. **候选目标集合**：配置 `radar.candidate_targets` 列表（初始为用户已有字段缓存的组合，例如 `USA/1/TOP3000/fundamental6`），以及可选的"自动发现"——遍历 `datafields_cache` 中已缓存的数据集。
3. **为每个目标打分**：
   ```text
   gap      = 1 / (1 + 该目标在 OS 中的条数)
   corr_pen = 该目标历史 PROMISING 候选的 portfolio_max_corr 平均值（没有数据取 0.3）
   hit      = 该目标历史 (PROMISING 数 + 1) / (回测数 + 4)        # 平滑
   bonus    = 金字塔/比赛加成（现有 account_radar 结果，权重 radar.pyramid_weight 默认 0.1）
   target_score = gap * (1 - corr_pen) * hit * (1 + bonus)
   ```
4. `next_targets(k=3)` 返回得分前 k 的目标；Planner 在它们之间轮询派发任务。T18 完成后，改为按 T18 的分配比例派发。
5. 结果写入 `reports/diversification_radar_latest.md`，并在 Web 雷达面板展示。
6. **测试**：构造 OS 全在 A 数据集的情况 → B 数据集排名靠前；历史命中率高的目标排名靠前。

**验收**：测试通过；`harness_cli radar --diversification --dry-run` 能输出排序结果。

---

### T17 知识库版本化与回滚（P2）

**目标**：决策树和黑名单由系统自动修改，但每次修改都可追溯、可撤销。

**涉及文件**：新建 `core/kb_history.py`、`tests/test_kb_history.py`；修改 `pipelines/delta_distiller.py`、`core/kb_store.py`（`save_markdown_doc`）、`harness_cli.py`。

**步骤**：

1. 所有写 `kb/decision_trees/`、`kb/playbooks/`、`kb/blockers/` 的地方统一调用 `kb_history.write_with_history(path, new_content, *, actor: str, reason: str)`：
   - 写入前把旧内容复制到 `kb/.history/<相对路径>/<YYYYmmdd_HHMMSS>_<actor>.md`；
   - 在 `kb/.history/CHANGELOG.jsonl` 追加一行 `{"ts","path","actor","reason","rev"}`。
   - `actor` 取值：`user_web` / `distiller` / `blocker`。
2. CLI：`harness_cli kb-history [--path ...]` 列出版本；`harness_cli kb-rollback --path <rel> --rev <ts>` 回滚（回滚本身也记一个新版本）。
3. 每周（Planner 新增每周规则）生成 `reports/kb_weekly_<YYYY-WW>.md`：本周新增处方、新增黑名单、用户手改记录；然后发通知 `kb_weekly`。
4. `kb/.history/` 纳入 git。
5. **测试**：写入 → 有历史；回滚 → 内容恢复且新增一条记录。

**验收**：测试通过。

---

### T18 自适应额度分配（P3）

**目标**：把更多额度分给近期投入产出比高的方向，同时保留一部分做探索。

**涉及文件**：新建 `pipelines/allocator.py`、`tests/test_allocator.py`；修改 `pipelines/planner.py`。

**步骤**：

1. **臂（arm）**= (region, dataset, job_type)；job_type 中的 enhance 再按 template_id 分组（来自 T14）。
2. 每条臂维护 Beta(α, β)：每 4 条回测中只要有 1 条 `score > min_delta_for_promising` 就记为成功（α+1），否则 β+1。只统计最近 `allocator.window_days`（默认 14）天的数据。
3. Thompson 采样：每次 Planner 需要派发 sim 任务时，对每条臂抽样，取最大者；但以 `allocator.explore_ratio`（默认 0.15）的概率改为均匀随机选择。
4. 与 T16 的关系：T16 给出候选目标集合，T18 在集合内部做分配。
5. **测试**：固定随机种子；一条臂成功率显著更高 → 长期被选中比例 > 60%；探索比例生效。

**验收**：测试通过；看板中新增"各臂分配比例"表格。

---

### T19 回放演练模式（P3）

**目标**：演练模式不再使用纯随机数，而是基于真实数据，用来回归测试流程，并离线评估规则修改的效果。

**涉及文件**：新建 `core/dry_run_adapter.py`（把 `run_phase2.DryRunWQBAdapter` 迁移过来）、`core/replay_adapter.py`、`tests/test_replay_adapter.py`；修改 `harness_cli.py`（新增 `--replay` 参数）。

**步骤**：

1. 把 `DryRunWQBAdapter` 从 `run_phase2.py` 移到 `core/dry_run_adapter.py`；`run_phase2.py` 中保留 `from wqb_harness.core.dry_run_adapter import DryRunWQBAdapter  # 兼容旧导入`。更新 `harness_cli.py` 和 3 个测试的导入。
2. `ReplayWQBAdapter(source_db: Path)`：只读打开生产库的副本（`backup_sqlite` 复制到临时文件）：
   - 表达式加设置的 MD5 在库中能找到 → 返回真实记录（含 PnL）；
   - 找不到 → 从同 dataset、同 tier 的真实记录中按固定随机种子抽一条，替换表达式后返回，并在 `raw_error` 之外的元数据中标注 `synthetic=True`；
   - `check_prod_correlation` 返回库中真实值，没有则返回 0.5；`mark_alpha_blue` 不做任何事。
3. CLI：`--replay` 隐含 `--dry-run`，使用演练库。
4. **测试**：MD5 命中返回真实值；未命中可复现（同一种子结果相同）。

**验收**：测试通过；`harness_cli daemon --replay --once` 能跑通。

---

### T20 运维（P2）

**目标**：长时间无人值守下的稳定性。

**涉及文件**：新建 `core/logging_setup.py`、`scripts/install_autostart.ps1`；修改 `harness_cli.py`、`scheduler.py`、`planner.py`。

**步骤**：

1. **日志**：`logging_setup.configure(log_dir=PACKAGE_ROOT/"logs")`，使用 `RotatingFileHandler("harness.log", maxBytes=10MB, backupCount=10, encoding="utf-8")` 加控制台输出；守护进程和 CLI 入口都调用它。
2. **备份**：Planner 每日任务 `backup` → `backup_sqlite(wqb_state.db, data/backups, keep=14)`；同时备份 `kb/`（打包为 zip，保留 8 份）。
3. **磁盘**：每小时检查 `shutil.disk_usage`，剩余 < 2GB → 发通知 `disk_low`；检查 `wqb_state.db` 体积，超过 2GB 时提示清理 `pnl_json`（不自动删除）。
4. **心跳**：守护进程每 30 秒写 `daemon_state(key='heartbeat')`；Web 显示"最后心跳 x 秒前"，超过 120 秒标红。
5. **开机自启**：`scripts/install_autostart.ps1`：
   ```powershell
   $bat = Join-Path $PSScriptRoot "..\start_daemon.bat" | Resolve-Path
   schtasks /Create /F /TN "WQBHarnessDaemon" /TR "`"$bat`"" /SC ONLOGON /RL LIMITED
   ```
   只生成脚本，**不要替用户执行**；在文档中告诉用户如何运行和卸载（`schtasks /Delete /TN WQBHarnessDaemon /F`）。
6. **崩溃通知**：`start_daemon.bat` 的循环中，非正常退出时调用 `harness_cli notify --event daemon_crashed`（新增一个小命令）。

**验收**：测试通过；日志文件会轮转；备份文件生成。

---

### T21 工程整理（P3，最后做）

**目标**：降低后续维护成本。**纯重构，不改任何行为。**

**步骤**（每一步单独提交，每步后跑全量测试）：

1. **文档合并**：新建 `docs/`；把 `PHASE0_PHASE1_HANDOVER_REPORT.md`、`PHASE2_HANDOVER_REPORT.md`、`PHASE2_5_AND_3_HANDOVER_REPORT.md` 移到 `docs/archive/`；把旧手册更新为 `docs/README.md`（反映 T00–T20 之后的状态：守护进程、待确认页、看板）；`AGENTS.md` 更新为新的工作流（以守护进程为主，CLI 命令为辅），并加入 §0.1 的红线；根目录的 `项目交接与架构说明.md` 改为一行指向 `docs/README.md`。
2. **`run_phase2.py`**：确认 T19 已完成迁移；如果它的 `run-all` 等子命令已被 `harness_cli` 覆盖，则删除该文件以及 `test_run_phase2.py` 中的重复用例（先确认被删的测试场景已被其他测试覆盖）。
3. **拆分 `harness_cli.py`**（46KB）：建 `pipelines/cli/` 包，每组子命令一个模块（`seeds.py`、`enhance.py`、`optimize.py`、`audit.py`、`kb.py`、`daemon.py`、`metrics.py`），`harness_cli.py` 只保留解析器组装和 `main`。外部入口 `python -m wqb_harness.pipelines.harness_cli` 保持不变。
4. **拆分 `storage.py`**（52KB）：建 `core/storage/` 包，`__init__.py` 导出 `StorageManager`、`compute_alpha_md5`、`DuplicateBatchError`（导入路径保持兼容）；按表拆成 mixin（`alphas.py`、`os_pnl.py`、`seeds.py`、`optimization.py`、`cache.py`、`jobs.py`、`quota.py`、`review.py`），`schema.py` 放 DDL 和迁移。
5. 删除 T03 中留下的弃用参数（`brain_runtime_mod` 等）。
6. `pyproject.toml` 的 description 更新；版本号改为 `0.2.0`。

**验收**：测试数量 ≥ 拆分前，全部通过；`python -m wqb_harness.pipelines.harness_cli --help` 输出的子命令与拆分前一致（加上新增的命令）。

---

## §6 附录

### 6.1 新增数据表汇总

| 表 | 任务 | 用途 |
|---|---|---|
| `job_queue` | T08 | 任务队列 |
| `daemon_state` | T08 | 守护进程心跳、上次执行时间等键值 |
| `quota_ledger` | T10 | 每日额度账本 |
| `official_check_limits` | T07 | 平台官方检查项阈值 |
| `review_decisions` | T12 | 用户审阅记录 |
| `notifications` | T13 | 通知 |

`alphas_record` 新增列：`portfolio_delta_sharpe`、`portfolio_score`、`portfolio_max_corr`、`score_version`、`scored_at`（T05）；`template_id`（T14）；`family_id`、`dsr`（T15）。

### 6.2 新增配置键汇总（全部写进 `settings.yaml`，带默认值）

| 键 | 默认 | 任务 |
|---|---|---|
| `http.quota_exceeded_markers` / `http.concurrency_markers` | 见 T02 | T02 |
| `simulation.poll_max_wait_seconds` | 1800 | T02 |
| `simulation.max_concurrent_batches` | 2 🔴 | T09 |
| `auth.credentials_file` | `D:\打工人\user_config.json` | T03 |
| `portfolio_objective.*` | 见 T05 | T05 |
| `symptom_optimizer.parent_rank_by` | `portfolio_score` | T06 |
| `optimization_guard.stage_a_sharpe_mult` / `stage_a_fitness_mult` | 1.0 | T07 |
| `daemon.planner_interval_s` / `os_sync_interval_h` / `min_pending_seeds` / `default_targets` | 30 / 24 / 40 / `[USA/1/TOP3000/fundamental6]` | T08 |
| `quota.daily_sim_limit` / `reset_timezone` / `reserve_ratio_for_audit` | 0 🔴 / UTC 🔴 / 0.15 | T10 |
| `harness.mode` | `auto_llm` | T11 |
| `review.max_pending` | 30 | T12 |
| `notify.webhook_format` | `wecom` | T13 |
| `anti_overfit_and_dedup.max_variants_per_family` / `overfit.min_dsr` / `overfit.neutralization_swap_test` | 48 / 0.90 / false | T15 |
| `radar.candidate_targets` / `radar.pyramid_weight` | — / 0.1 | T16 |
| `allocator.window_days` / `allocator.explore_ratio` | 14 / 0.15 | T18 |

### 6.3 Alpha 状态机（`alphas_record.status`）

```mermaid
stateDiagram-v2
    [*] --> SIMULATED: 回测完成
    [*] --> ERROR: 回测报错
    SIMULATED --> PROMISING: 官方硬门槛通过 且 score > min_delta_for_promising
    SIMULATED --> REJECTED: 终审硬门槛未通过
    PROMISING --> REJECTED: 终审未通过（自相关 / ProdCorr / LOW_PORTFOLIO_DELTA / LOW_DSR / Rank-Sign）
    PROMISING --> PENDING_REVIEW: 终审全部通过
    PENDING_REVIEW --> APPROVED: 用户通过（自动标蓝）
    PENDING_REVIEW --> REJECTED_BY_USER: 用户拒绝（理由写入知识库）
    APPROVED --> [*]: 用户去官网提交，sync_os 同步入组合
```

> 旧状态 `BLUE` 视为 `APPROVED`；T12 中新增一次性迁移：`UPDATE alphas_record SET status='APPROVED' WHERE status='BLUE'`。

### 6.4 术语

| 术语 | 含义 |
|---|---|
| OS 组合 | 账号中已提交且处于活跃状态的 Alpha 集合（本地表 `os_alphas_pnl`） |
| ΔSharpe | 候选加入 OS 组合后，组合年化 Sharpe 的变化量 |
| portfolio_score | ΔSharpe 经过衰减和相关性折扣后的最终得分（T05） |
| Exact-4 | 每次批量回测必须正好 4 条表达式，共用同一组设置 |
| 家族 family | 同一个种子衍生出的所有变体 |
| DSR | Deflated Sharpe Ratio，按试验次数校正后的 Sharpe 显著性概率 |
| 🔴 | 需要用户授权或用户提供参数，AI 必须停下来询问 |
