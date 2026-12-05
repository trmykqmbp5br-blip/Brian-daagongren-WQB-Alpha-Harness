# WQB Alpha Harness 蓝图收口与近期提交审计施工单

> **基线提交**：`5e7e321`（对比 `d30b46f`）  
> **架构遵循**：严格对齐 `ai_studio_code.md`（七大范式转移）与 `REFACTOR_BLUEPRINT.md`（Gap 1 分层契约）  
> **红线约束**：永不自动提交 Alpha；规则只在 `core/` 与 `settings.yaml` 定义一次；不新增平行 CLI 命令；保持 Windows + Python 3.12 + SQLite 零重依赖。

## 零、近期提交（`d30b46f → 5e7e321`）代码审计结论

整体来看，`96faf95` 与 `5e7e321` 的 9 项线上止血修复质量扎实：`_quota_day` 时区对齐、`ast_sandbox.py` 透传 `universe`、`quality_gate.py` 拦截 `QUICK` 未测检查项与修复 `gate evidence` 的 `verdict` 映射、`ledger_digest.py` 单遍容错读取、`web/server.py` 子进程与 reader 线程清理、`brief.py` 零副作用开工简报均无回归。

但在代码逐行 diff 中发现 **3 个真实隐患 + 1 处兼容提醒**，需并入本次施工单顺手修复：

| 编号 | 严重度 | 位置 | 问题描述 | 修复方向 |
| :--- | :--- | :--- | :--- | :--- |
| **BUG-A** | 高 | `wqb_harness/sim_runner.py:165-177` | GLB 双槽位使用嵌套 `with _sem.slot()`：若全局剩余 2 槽且 2 个 GLB 子代理并发各占 1 槽，双方各自死等 120s 全部超时（经典嵌套锁死锁）。 | 在 `SimSlotSemaphore` 提供原子多槽获取（或拿不到第 2 槽时立刻释放第 1 槽并退避重试）。 |
| **BUG-B** | 中 | `wqb_harness/core/wqb_adapter.py:1111-1168` 与 `http_client.py:116` | `BrainHttp._poll_abort` 是实例级共享 `Event`。并发批次共用同一 `BrainHttp` 时，A 批 `clear()` 会清掉 B 批取消信号，A 批超时 `set()` 会误杀 B 批健康轮询。 | 将 `abort_event` 改为按批次创建的局部 `threading.Event()` 透传进 `poll(..., abort_event=...)`。 |
| **BUG-C** | 中 | `wqb_harness/core/expression_gate.py:345-380` | 新增的 `datafields_cache` 校验块与下方原有的 `if gc.validate_fields and storage is not None` 块存在重复查询，且 `except` 分支将 `catalogue` 赋值为 `{}` 而非 `set()`。 | 合并为单一校验函数（复用一次 DB 连接，保留 `is_complete = 1` 完整性守卫）。 |
| **BUG-D** | 低 | `wqb_harness/core/kb_sync.py:305` | f-string 使用了 Python 3.12+ 专属嵌套引号语法，在 3.11 环境会报 `SyntaxError`。 | 拆出局部变量消除嵌套引号，提升跨版本兼容性。 |

## 一、P0：补齐 `core/` 数据契约与收益质量闸门（堵死低换手/低收益僵尸因子）

### 1.1 字段透传：`SimResult` 与解析器补齐 `returns`、`drawdown`
- **修改文件**：`wqb_harness/core/models.py`、`wqb_harness/core/wqb_adapter.py`、`wqb_harness/ledger_digest.py`
- **具体改动**：
  1. `models.py:75-95`：`SimResult` 新增：
     ```python
     returns: float | None = None
     drawdown: float | None = None
     ```
  2. `wqb_adapter.py:458-480`：`_parse_alpha_detail_to_sim_result` 从 `is_block` 读取 `returns=_as_float_or_none(is_block.get("returns"))` 与 `drawdown=_as_float_or_none(is_block.get("drawdown"))`。
  3. `ledger_digest.py`：`alpha-index.tsv` 新增 `returns`、`drawdown` 列（兼容读取旧 TSV），使 Agent 和人工确认台都不再对收益与回撤失明。

### 1.2 收益质量门收口进 `settings.yaml` + `core/gates.py`
- **知识库依据**：
  - [Returns 不到 5% 别再调 decay：Returns ≈ margin × 换手 × 500](https://drive.google.com/file/d/1RG3mrEv325ejDFHePKX4domicxxW5kHK/view?usp=drivesdk)（`Returns >= 5%` ⟺ `margin_bps * turnover_pct >= 100`；`decay` 最多动 3%，换中性化可动 46%）
  - [Fitness 有一条 0.125 的地板](https://drive.google.com/file/d/19d5tQf9v9HM1YskqyFRx8XRxlo_V44V4/view?usp=drivesdk)（换手低于 12.5% 继续压换手对 Fitness 贡献为 0）
  - [换手不是越低越好：12 条实测件告诉我甜点在哪](https://drive.google.com/file/d/1ccOuB29BF0mSYLEGqZ9K9YY6Y3g9mkUu/view?usp=drivesdk)（RA 甜点 15%–22%、PPA 10%–20%；`<5%` OS 极脆弱且回撤抬升）
  - [低换手≠稳健：turnover 的三个隐形侵蚀点，和 trade_when 别用反了](https://drive.google.com/file/d/1DidORmx_ltcghS_HHgLR7_pxo_E8ALFF/view?usp=drivesdk)
- **修改文件**：`wqb_harness/config/settings.yaml`、`wqb_harness/core/gates.py`、`wqb_harness/quality_gate.py`
- **配置新增（`settings.yaml`）**：
  ```yaml
  income_quality_gate:
    min_returns: 0.05                 # 年化收益硬下限 5%
    min_margin_tvr_product: 100.0     # margin(bp) * turnover(%) >= 100（无 returns 字段时兜底）
    min_turnover_hard: 0.05           # 换手 < 5% 直接判 LOW_TVR_ZOMBIE
    low_turnover_warn_below: 0.10     # 5%–10% 告警，要求 returns >= 0.08
    low_turnover_min_returns: 0.08
    max_drawdown: 0.10                # 最大回撤硬上限 10%
    min_ret_dd_ratio: 1.0             # returns / drawdown >= 1.0
    stale_trade_when_max_tvr: 0.08    # trade_when(..., -1) 且换手 < 8% 标 STALE_HOLDING_RISK
  ```
- **代码实现**：
  1. 在 `core/gates.py` 新增纯函数 `evaluate_income_quality(sim: SimResult, cfg: dict) -> dict`（返回 `passed: bool`、`hard_reasons: list[str]`、`warnings: list[str]`、`effective_returns: float | None`、`prescription: str | None`）。
  2. 当触发 `LOW_RETURNS` 或 `LOW_TVR_ZOMBIE` 时，`prescription` 明确返回 `"SWITCH_NEUTRALIZATION_OR_REMOVE_TRADE_WHEN_NEG1_DO_NOT_INCREASE_DECAY"`，直接喂给 `wqb-repair`。
  3. `quality_gate.py:screen` 直接调用 `evaluate_income_quality(sim, cfg)`，零重复规则；硬失败并入 `hard_failures` 触发 `REJECT`。

## 二、P0：打通 SC / PC / PPAC 直查与本地 4 年精确自相关（不造新命令）

- **知识库依据**：
  - [快速查询 Self、Prod、Power Pool Correlations](https://drive.google.com/file/d/1Fb9ZkYFxQgJXuLgkgZkhrfm1FxovTf3j/view?usp=drivesdk)（提交前直查 `/correlations/self`、`/correlations/prod`、`/correlations/power-pool`）
  - [把 Self-Correlation 搬到本地：用 daily-pnl 精确复现平台口径，实测最大误差 0.00004](https://drive.google.com/file/d/1GvYgGnQ0HusZVnpVyTGJ9hoYSKWEC93f/view?usp=drivesdk)（`/recordsets/daily-pnl` 近 4 年 Pearson 相关）
- **设计约束**：遵循 `REFACTOR_BLUEPRINT.md §2`，**不另造 `wqb corr` 平行命令**，原地升级现有 `wqb gate selfcorr` 与 `wqb gate prodcorr`，直接落盘到 `confirmation_desk.py:72-85` 已识别的 `audits/selfcorr_<ID>.json` 与 `audits/prodcorr_<ID>.json`。

### 2.1 `core/brain_api.py` 与 `core/wqb_adapter.py`
1. `brain_api.py` 复用 `get_prod_corr` 的 `Retry-After` 轮询逻辑，新增：
   - `get_self_corr(http, alpha_id, *, max_wait_s=300)` → `GET /alphas/{id}/correlations/self`
   - `get_power_pool_corr(http, alpha_id, *, max_wait_s=300)` → `GET /alphas/{id}/correlations/power-pool`
   - `get_alpha_daily_pnl(http, alpha_id, *, max_wait_s=300)` → `GET /alphas/{id}/recordsets/daily-pnl`
2. `wqb_adapter.py` 新增：
   - `check_self_correlation(alpha_id) -> float`
   - `check_power_pool_correlation(alpha_id) -> float`
   - `get_alpha_daily_pnl(alpha_id) -> dict[str, float]`
   - 升级 `sync_os_alphas()`：增量拉取已提交 Alpha 的 `daily-pnl` 并持久化到本地缓存（`pnl_store/` 或 `os_alphas_pnl` 表），仅保留近 4 年（`>= max_date - 4y`）以复现平台 SC 口径。
   - **修正误导注释**：更新 `wqb_adapter.py:469-476` 注释，明确说明 `is.selfCorrelation` 仅在已提交详情中直接内嵌，未提交 Alpha 应通过 `wqb gate selfcorr`（本地 4 年 `daily-pnl` 或 `--live` 调 `/correlations/self`）获取。

### 2.2 原地升级 `wqb gate selfcorr` 与 `wqb gate prodcorr`（`cli.py` + `quality_gate.py`）
1. **`uv run wqb gate selfcorr --alpha-id <ID> --campaign <dir> [--live] [--os-pnls <json>]`**：
   - 未传 `--os-pnls` 时，自动从本地 OS `daily-pnl` 缓存加载（若本地为空且带 `--live` 则自动触发一次 `sync_os_alphas`）；
   - 传 `--live` 且本地无 OS 样本（或显式要求平台复核）时，直调 `adapter.check_self_correlation(alpha_id)`；
   - 自动将结果写入 `campaigns/<dir>/audits/selfcorr_<ID>.json`（含 `max_corr`、`self_corr`、`source: local_4y|platform_live`、`verdict`）。
2. **`uv run wqb gate prodcorr --alpha-id <ID> --campaign <dir> [--live] [--channel RA|PPA|ATOM] [--prod-corr <float>]`**：
   - 传 `--live` 时，自动先检查 `audits/selfcorr_<ID>.json`（`SC < 0.50`）与 `pc_preflight`，持 `.state/pc_rate_limit.lock` 锁调用 `adapter.check_prod_correlation(alpha_id)`；若 `--channel PPA` 同步调用 `adapter.check_power_pool_correlation(alpha_id)`；
   - 自动写入 `campaigns/<dir>/audits/prodcorr_<ID>.json`（含 `prod_corr`、`power_pool_corr`、`verdict`）。

## 三、P1：用现有五维确认卡做唯一“下一跳路由器” + 单轨道硬预算熔断

- **知识库依据**：
  - [WQ Agent Kit：回执驱动下一步 + 多目标独立轨道](https://drive.google.com/file/d/1617KU8AqOnrotFneb_OErD8_a2kRM0Vo/view?usp=drivesdk)
  - [BOUNDARY：硬预算上限防止单赛道吞并全局配额](https://drive.google.com/file/d/11B9l5xtaOeG_gQB0mm2FScpgP1vDLFBr/view?usp=drivesdk)
  - [研究预算分配器：L1 宽筛 → L2 深化上限 → L3 早验 SC/PC](https://drive.google.com/file/d/1yGWhiAx1uq4GHM1govou31QZQs5YIYhy/view?usp=drivesdk)

### 3.1 `confirmation_desk.py` 输出确定性 `next_cmd`（不另造状态机）
- **修改文件**：`wqb_harness/confirmation_desk.py`、`wqb_harness/cli.py`
- **具体改动**：
  - `build_health_card(alpha_id, campaign_dir)` 已按固定顺序检查 `DIMENSIONS = ("base_gate", "end_gate", "pc_sc", "robust", "skeptic")`。
  - 新增字段 `next_cmd: str | None`，按首个未 PASS 的维度输出唯一可执行命令：
    - 缺 `base_gate` → `uv run wqb gate screen --campaign <dir> --channel <ch>`
    - 缺 `end_gate` → `uv run wqb gate end-gate --campaign <dir>`
    - 缺 `pc_sc`（细分为缺 SC / 缺 PC）→ `uv run wqb gate selfcorr --alpha-id <id> --campaign <dir> --live` 或 `uv run wqb gate prodcorr --alpha-id <id> --campaign <dir> --live`
    - 缺 `robust` → `uv run wqb robust --alpha-id <id> --campaign <dir>`
    - 缺 `skeptic` → `uv run wqb state pack-skeptic --alpha-id <id> --campaign <dir>`（后接独立子代理与 `verify-skeptic`）
    - 五维全绿 → `READY_FOR_HUMAN_CONFIRM_DESK`
  - `summarize_card()` 在 stdout 末尾附带 `next_cmd=...`，让 `wqb review` 成为内环推进的唯一确定性指针。

### 3.2 单轨道硬预算熔断（`CURRENT.json` + `sim_runner.py`）
- **修改文件**：`wqb_harness/sim_runner.py`、`wqb_harness/state_gov.py`、`wqb_harness/cli.py`
- **具体改动**：
  1. `CURRENT.json` 支持可选 `budget` 块：
     ```json
     "budget": {
       "max_legs": 25,
       "max_polish_legs_per_seed": 8,
       "used_legs": 0
     }
     ```
  2. `wqb sim` 新增可选参数 `--max-legs <int>`（首次写入或更新 `CURRENT.json` 的 `budget.max_legs`）。
  3. `sim_runner.py` 在提交 live batch 前校验 `used_legs + len(expressions) <= max_legs`；超额直接 fail-closed 返回 `{"ok": False, "stage": "budget", "code": "TRACK_BUDGET_EXHAUSTED", "next_action": "CLOSE_TRACK_AND_REPORT"}`（CLI 退出码 `42`），从物理上阻止单条赛道吃掉 80% 算力。
  4. 每次 live batch 完成后自动累加 `budget.used_legs` 并刷新 `CURRENT.json` 快照。

### 3.3 修复并发底座隐患（BUG-A / BUG-B / BUG-C / BUG-D）
1. `core/sim_slot_semaphore.py` + `sim_runner.py`：新增 `slots(count, timeout_s=...)`，当 `count == 2`（GLB）拿不到第 2 槽时立刻释放第 1 槽并随机退避重试，消除双槽死锁。
2. `core/http_client.py` + `core/wqb_adapter.py`：`BrainHttp.poll()` 接受局部 `abort_event: threading.Event | None = None`，由每次 `submit_multi_simulation` 各自创建独立 `Event`，移除共享 `self.http._poll_abort`。
3. `core/expression_gate.py`：合并两段 `datafields_cache` 校验为单一函数，消除重复查询与 `catalogue = {}` 类型不一致。
4. `core/kb_sync.py:305`：拆分嵌套引号 f-string 为常规变量插值。

## 四、P2：宪法与技能对齐蓝图边界（自主闭环 + 真实子代理）

- **知识库依据**：
  - [DSBot：四条刚性停机条件](https://drive.google.com/file/d/1n5BqGKRFr4UktUu5krcTV5_hR0zcLlkI/view?usp=drivesdk)
  - [QuantNight：外环派目标、内环全自主闭环](https://drive.google.com/file/d/1hZA3DKqdZGCjVFAwOvjNI5fuJxhCcXx8/view?usp=drivesdk)
  - [TL-AUTO：双层验收门 + 反放弃阶梯](https://drive.google.com/file/d/1v-ta9TVKeE7EMSAXQrwKonXEChM9yAj_/view?usp=drivesdk)

### 4.1 `AGENTS.md`（保持总大小 `<= 18,432` 字节）
1. 新增 **`§0.1 全自主执行与四条刚性停机条件`**：
   - 仅允许在 4 种条件下停机交卷：① 候选通过 `wqb review` 五维全绿（停在 Web 确认台待人工拍板）；② 存在 `.state/STOP` 或用户喊停；③ 账号认证/CAPTCHA 级真实阻塞；④ 触发 `TRACK_BUDGET_EXHAUSTED`。
   - **明令禁止**在挖矿中途停下来向用户出选择题（如“选 1 还是 2 / 是否继续”）；只要 `wqb review` 返回 `next_cmd` 就自主推进到底。
2. 新增 **`§1.3 多赛道并行派发协议（对齐外环边界）`**：
   - 用户一次下发 `>= 2` 条赛道（如 RA + PPA + Theme）时，主会话切换为**顶层调度者**：为每条赛道各自初始化独立 `campaigns/<track_id>/` 与均分 `budget.max_legs`，并行派生独立子代理各自跑完单赛道内环闭环；主会话禁止亲自调 `wqb sim`，只汇总各赛道最终结果表。

### 4.2 `.agents/skills/wqb-skeptic-gate/SKILL.md` 与 `.agents/skills/wqb-orchestrator/SKILL.md`
1. `wqb-skeptic-gate/SKILL.md`：绑定当前宿主（Antigravity）派生无上下文独立子代理的实际调用契约（只传 `audits/skeptic_pack_<ID>.json` 路径与 `pack_sha256`）；若宿主无子代理能力则保持 `wqb review` 的 `skeptic` 维度为红灯，严禁跳过或自问自答。
2. `wqb-orchestrator/SKILL.md`：补充“单赛道直接续跑 / 多赛道拆分独立 `campaigns/<track_id>/` 并派发子代理”的路由分支，保持 `<= 100` 行上限。

## 五、回归验收清单（`pytest` + 静态契约）

施工完成后须在本地 Python 3.12 环境通过全量回归（原 616 tests + 以下新增测试）：

1. **收益质量门测试（`test_income_quality_gate.py`）**：
   - 回放 `XgVgPpw0` 样本（`Sharpe=2.41, Fitness=1.32, Turnover=0.036, Margin=20.7bp, returns=0.0373`）→ `screen` 必须返回 `REJECT`（含 `LOW_RETURNS` + `LOW_TVR_ZOMBIE` + 修复处方）。
   - 正常甜点因子（`Turnover=0.16, Margin=12bp, returns=0.096, drawdown=0.06`）→ `screen` 返回 `PASS`。
   - `trade_when(..., -1)` 且 `Turnover=0.06` → 产出 `STALE_HOLDING_RISK` 告警。
2. **SC/PC/PPAC 直查与本地 4 年 SC 测试（`test_corr_live_and_local.py`）**：
   - 模拟 `/correlations/self`、`/correlations/prod`、`/correlations/power-pool` 的 `Retry-After` 轮询与 `audits/selfcorr_<ID>.json`、`prodcorr_<ID>.json` 自动落盘；
   - 本地 4 年窗口 `daily-pnl` 计算与平台口径一致；
   - `confirmation_desk.build_health_card` 直接读取落盘文件后 `pc_sc` 维度翻绿，并正确输出 `next_cmd`。
3. **硬预算与并发安全测试（`test_track_budget_and_locks.py`）**：
   - `used_legs + batch > max_legs` 时 `sim_runner` 返回 `TRACK_BUDGET_EXHAUSTED` 且不发网络请求；
   - 2 个并发线程抢占 `max_slots=2` 的 GLB 双槽位不会死锁；
   - 2 个并发批次共用同一 `BrainHttp` 时，A 批超时取消不会误杀 B 批。
4. **宪法与红线校验**：
   - `uv run wqb state check-constitution` 返回 `PASS`（`AGENTS.md <= 18,432B`、`wild=0`、`skills=9/9` 各 `<= 100` 行）；
   - CI 静态扫描确认无任何模块绕过 Web 确认台直接调用 `submit_authorized_alphas`。
