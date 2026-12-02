# `wqb_harness` 新增功能（Forum Wheels 1~7）审查修复方案

> **适用范围**：`wqb_harness` 代码库（对应 `test_forum_wheels.py` 覆盖的 7 项新增特性）  
> **执行方式**：本文档可直接作为修复指令交给 Antigravity（反重力）逐项落地并执行 `pytest` 回归验证。

---

## 0. 修复总览与执行优先级

| 优先级 | 编号 | 问题摘要 | 涉及文件 | 影响范围 |
| :---: | :---: | :--- | :--- | :--- |
| **P0** | BUG-01 | Genius Net-Impact 闸门“只算不拦”且算子计数漏算中缀/未去重 | `core/gates.py`, `pipelines/payout_ranker.py`, `pipelines/alpha_submitter.py` | 实盘提交风控（Wheel 5） |
| **P0** | BUG-02 | `handoff.py` 拼错 `POWER_POOL` 致 PPA 数量永远统计为 0 | `pipelines/handoff.py` | 会话交接与仓位统计（Wheel 2/5） |
| **P0** | BUG-03 | `ProdCorrLock` 自适应限流未透传配置、Header 单一、多进程写锁覆盖 | `core/wqb_adapter.py` | 相关性查询限流稳定性（Wheel 2） |
| **P0** | BUG-04 | `ingest_hypothesis_task` 对 `custom_templates` 重复拼接与命名冲突 | `pipelines/hypothesis_compiler.py` | 假说编译与任务入库 |
| **P1** | BUG-05 | MWIS / Greedy 正交选优未拦截负相关镜像双胞胎 | `pipelines/payout_ranker.py` | 组合正交选优（Wheel 6） |
| **P1** | BUG-06 | `QuotaGuard` 切日写死 `-12h` 未适配美东冬令时（12:00~13:00 差 1 小时） | `core/quota.py`, `config/settings.yaml` | 每日额度对账（Wheel 1） |
| **P1** | BUG-07 | Canary PATCH 护标签仅在标签“全空”时触发，漏判“部分丢失” | `pipelines/alpha_submitter.py` | 线上 Alpha 标签保护（Wheel 5） |
| **P1** | BUG-08 | Multi-Sim 子任务超时只删当前 child，未取消同批其余 child | `core/wqb_adapter.py` | 并发槽位释放（Wheel 3） |
| **P1** | BUG-09 | RELAY 会话反馈未过滤 `ERROR` / `sharpe IS NULL` 记录，拉低模板均分 | `pipelines/hypothesis_compiler.py` | 跨轮次反馈质量（Wheel 7） |
| **P2** | RISK-10 | `expression_gate.py` 中 `py-fastplus` 注释为 advisory 但实际硬阻断 | `core/expression_gate.py` | 合法表达式误杀风险 |

---

## 1. P0 高危 Bug 修复详述（必须优先修复）

### BUG-01：Genius Net-Impact 闸门“只算不拦”且算子计数口径错误

#### 1.1 涉及位置
- `core/gates.py` -> `evaluate_genius_net_impact(...)`
- `pipelines/payout_ranker.py` -> `rank_payout(...)`, `_build_report(...)`
- `pipelines/alpha_submitter.py` -> `preflight_check_alpha(...)`

#### 1.2 问题根因
1. **算子计数口径双错**：`evaluate_genius_net_impact` 仅遍历 `ast.Call` 并执行 `eff_ops += 1`。
   - 漏算了中缀/一元运算符（`ast.BinOp` 如 `+`, `-`, `*`, `/`, `**`；`ast.UnaryOp` 如 `-x`），而 WQB 平台会将它们计为 `add`, `subtract`, `multiply`, `divide`, `power`, `reverse`。
   - 未对算子名称去重，而 Genius Tie-Breaker 考核的是 `Avg distinct Operators`（不同算子种类数）。
2. **下游只算不拦**：`rank_payout` 虽然计算了 `genius_ni` 并写入 `rec["genius_net_impact"]`，但 `tier_ok` 判定、`demote_reason` 以及 `_build_report()` 均未消费 `genius_ni["passed"]`；`preflight_check_alpha` 提交前也未做拦截。

#### 1.3 修复方案
1. **统一 `core/gates.py` 中的算子计数口径**：
   直接复用 `core/op_compressor.py` 中的 `measure_expression_complexity(expr)`（若因循环引用不便直接导入，则抽出公共 AST 解析函数或按同样映射收集 `distinct_ops: set[str]`）：
   ```python
   # core/gates.py -> evaluate_genius_net_impact
   from core.op_compressor import measure_expression_complexity

   comp = measure_expression_complexity(expr)
   distinct_ops = comp.get("genius_distinct_ops", 0)
   # 使用 distinct_ops 替代原来的 eff_ops 参与后续阈值与净影响计算
   ```
2. **在 `pipelines/payout_ranker.py` 中接入降级与报告展示**：
   - 在 `rank_payout` 中，若 `not genius_ni.get("passed", True)`：
     - 将 `tier_ok = False`（或把 `genius_ni.get("reasons", ["GENIUS_NET_IMPACT_FAIL"])` 追加到 `rec["demote_reasons"]`），防止被评为 Tier A 推荐提交。
   - 在 `_build_report` 中，为每个候选 Alpha 增加 Genius Net-Impact 状态列或否决原因标注（例如 `[GENIUS_VETO: LOW_FEE_CUSHION]`）。
3. **在 `pipelines/alpha_submitter.py` 中接入提交前硬校验**：
   - 在 `preflight_check_alpha` 中调用 `evaluate_genius_net_impact(...)`。
   - 若 `not res["passed"]` 且未显式传入 `force=True` / `bypass_genius_gate=True`，则将否决原因写入 `preflight_errors` 并阻止自动提交。

---

### BUG-02：`handoff.py` 拼错 PowerPool 类型名致 PPA 统计永远为 0

#### 2.1 涉及位置
- `pipelines/handoff.py` -> `build_handoff_summary(...)`

#### 2.2 问题根因
`core/wqb_adapter.py` 的 `sync_os_alphas` 写入数据库 `os_alphas_pnl.alpha_type` 的标准值是 `"POWER_POOL"`（带下划线），但 `handoff.py` 统计时只匹配了 `{"PPA", "POWERPOOL"}`，导致 `os_counts["ppa"]` 始终为 `0`。

#### 2.3 修复方案
将 `pipelines/handoff.py` 中对应的集合修改为包含 `"POWER_POOL"`：
```python
# pipelines/handoff.py -> build_handoff_summary
os_counts["ppa"] = sum(
    1 for r in os_rows
    if str(r[0] or "").upper() in {"PPA", "POWERPOOL", "POWER_POOL"}
)
```

---

### BUG-03：`ProdCorrLock` 自适应限流配置断接、Header 兼容性不足与并发写锁覆盖

#### 3.1 涉及位置
- `core/wqb_adapter.py` -> `WQBAdapter.__init__(...)`, `ProdCorrLock.update_from_headers(...)`

#### 3.2 问题根因
1. **配置未透传**：`WQBAdapter.__init__` 实例化 `ProdCorrLock` 时只传了 `cooldown_seconds`，丢弃了 `settings.yaml` 中的 `min_remaining_buffer` 和 `adaptive_min_spacing_s`。
2. **Header 名称单一**：只读取 `ratelimit-remaining` 和 `ratelimit-reset`，未兼容带 `x-` 前缀（`x-ratelimit-remaining` / `x-ratelimit-reset`）以及 `retry-after`。
3. **多进程并发覆盖**：进程 A 调用 `acquire()` 预约了未来时间槽并写入锁文件；进程 B 收到响应后在 `update_from_headers()` 里直接覆写 `now - cooldown + next_wait`，如果该值早于进程 A 预约的时间戳，会把进程 A 的预约冲掉，导致双进程同时打接口触发 429。

#### 3.3 修复方案
1. **透传配置参数**：
   ```python
   # core/wqb_adapter.py -> WQBAdapter.__init__
   corr_cfg = cfg.get("correlation", {})
   self.prod_corr_lock = ProdCorrLock(
       lock_path=...,
       cooldown_seconds=corr_cfg.get("prod_corr_cooldown_seconds", 300),
       min_remaining_buffer=corr_cfg.get("min_remaining_buffer", 2),
       adaptive_min_spacing_s=corr_cfg.get("adaptive_min_spacing_s", 15.0),
   )
   ```
2. **兼容多格式限流响应头**：
   ```python
   # core/wqb_adapter.py -> ProdCorrLock.update_from_headers
   h = {k.lower(): v for k, v in (headers or {}).items()}
   rem_raw = h.get("ratelimit-remaining") or h.get("x-ratelimit-remaining")
   reset_raw = h.get("ratelimit-reset") or h.get("x-ratelimit-reset")
   retry_after_raw = h.get("retry-after")
   ```
   若存在 `retry_after_raw`（如触发 429 时），优先取 `max(next_wait, float(retry_after_raw))`。
3. **写锁防倒退保护（单调不减或仅限更晚槽位）**：
   在 `update_from_headers` 获取文件排他锁后，先读取当前锁文件记录的 `existing_next_allowed_ts`（或 `existing_last_ts`）：
   - 如果 `existing_last_ts > now`（说明已有其他进程预约了未来槽位），则**不得将其调早**，仅当自适应算出的 `new_last_ts > existing_last_ts` 时才覆写（即 `final_ts = max(existing_last_ts, new_last_ts)`）。

---

### BUG-04：`ingest_hypothesis_task` 对 `custom_templates` 存在重复拼接与命名冲突

#### 4.1 涉及位置
- `pipelines/hypothesis_compiler.py` -> `ingest_hypothesis_task(...)`

#### 4.2 问题根因
当前逻辑无条件生成 `ai_1`, `ai_2` 并拼接到 `parsed.templates` 尾部：
```python
custom_dict = {f"ai_{i}": {"template": t} for i, t in enumerate(parsed.custom_templates, 1)}
eff_templates = list(parsed.templates) + [f"custom:{k}" for k in custom_dict.keys()]
```
- 若模型已在 `parsed.templates` 中写了 `"custom:ai_1"`，会导致该模板被重复展开两次，浪费回测额度。
- 若模型在 `parsed.templates` 中写了 `"custom:my_custom_tpl"`，会直接抛出 `SpecValidationError`。

#### 4.3 修复方案
1. 对 `eff_templates` 做**保序去重**。
2. 校验 `parsed.templates` 中所有 `custom:*` 引用：若引用名不在 `custom_dict` 中，且 `parsed.custom_templates` 存在未被引用的条目，可给出清晰的修复/报错提示或支持 `custom_templates` 同时接受 `list[str]` 与 `dict[str, str]`（若为 `dict` 直接保留自定义 key）。
```python
# pipelines/hypothesis_compiler.py -> ingest_hypothesis_task
if isinstance(parsed.custom_templates, dict):
    custom_dict = {k: {"template": v} for k, v in parsed.custom_templates.items()}
else:
    custom_dict = {f"ai_{i}": {"template": t} for i, t in enumerate(parsed.custom_templates, 1)}

seen = set()
eff_templates = []
for tpl in list(parsed.templates) + [f"custom:{k}" for k in custom_dict.keys()]:
    if tpl not in seen:
        seen.add(tpl)
        eff_templates.append(tpl)
```

---

## 2. P1 中危边界隐患修复详述

### BUG-05：MWIS / Greedy 正交选优未拦截负相关镜像双胞胎

- **涉及位置**：`pipelines/payout_ranker.py` -> `mwis_orthogonal_select(...)`, `greedy_orthogonal_select(...)`
- **问题根因**：冲突判定使用 `max(v_ij, v_ji) > thr`，只拦截正相关，导致相关性为 `-0.95` 的镜像因子被同时选入组合，实盘 PnL 互相抵消。
- **修复方案**：统一改为绝对值判定，与 `local_corr.py` 的 `multichannel_decay_prune` 保持一致：
  ```python
  if max(abs(v_ij), abs(v_ji)) > thr:
      # 标记为冲突边
  ```

### BUG-06：`QuotaGuard` 切日时区未适配美东冬令时

- **涉及位置**：`core/quota.py` -> `today(...)` 及 `config/settings.yaml`
- **问题根因**：`reset_timezone: "Asia/Shanghai"` + `reset_offset_hours: -12` 等价于写死 UTC-4（美东夏令时）。美东冬令时（UTC-5，每年 11 月至次年 3 月）WQB 切日为北京时间 **13:00**，每天 12:00~13:00 之间本地日期会提前翻天，导致与平台 `activities/simulations` 对账错位。
- **修复方案**：
  - 将 `config/settings.yaml` 默认值及 `QuotaGuard` 默认参数改为 `reset_timezone: "America/New_York"`、`reset_offset_hours: 0`。
  - `core/quota.py` 使用标准库 `zoneinfo.ZoneInfo(self.reset_timezone)` 直接取美东当地日期，自动跟随夏/冬令时切换。

### BUG-07：Canary PATCH 护标签漏判“部分丢失”

- **涉及位置**：`pipelines/alpha_submitter.py` -> `submit_authorized_alphas(...)`
- **问题根因**：`if not after_patch.get("tags"):` 仅在标签被彻底清空时才触发恢复；若原有 3 个标签、PATCH 误删了其中 1 个，不会触发回补。
- **修复方案**：改为集合差集检测：
  ```python
  before_set = set(before_tags or [])
  after_set = set(after_patch.get("tags") or [])
  missing_tags = before_set - after_set
  if missing_tags:
      restored_tags = sorted(before_set | after_set)
      # 触发 PATCH 恢复 restored_tags 并记录 warning
  ```

### BUG-08：Multi-Sim 子任务超时未取消同批其余子任务

- **涉及位置**：`core/wqb_adapter.py` -> `_submit_multi_simulation_impl(...)`
- **问题根因**：轮询 `children` 时，若第 `i` 个 child 超时，只取消了当前 `child_ref` 和父 `location`，第 `i+1..N` 个 child 可能仍在服务端占用并发槽位。
- **修复方案**：在超时异常处理块中，遍历整个 `children` 列表，对所有不在 `completed_children` 集合中的 `c_ref` 逐一调用 `api_cancel_simulation(c_ref)`（包裹 `try/except` 防止单个取消失败中断循环），最后再取消父 `location`。

### BUG-09：RELAY 会话反馈未过滤 `ERROR` / `sharpe IS NULL` 记录

- **涉及位置**：`pipelines/hypothesis_compiler.py` -> `build_relay_session_feedback(...)`
- **问题根因**：SQL 查询未排除报错或空分记录，代码将 `None` 转成 `0.0` 参与模板均分统计和 Worst-2 案例展示，污染了下一轮 AI 的判断。
- **修复方案**：在 SQL 的 `WHERE` 条件中增加过滤：
  ```sql
  AND sharpe IS NOT NULL
  AND COALESCE(UPPER(status), '') NOT IN ('ERROR', 'FAILED', 'CANCELLED')
  ```

---

## 3. P2 附带风险加固

### RISK-10：`expression_gate.py` 中 `py-fastplus` 定位与行为不一致

- **涉及位置**：`core/expression_gate.py` -> `validate_expression(...)`（或对应校验入口）
- **问题根因**：注释标明 `py-fastplus` 为 `advisory only`，但代码实际执行了 `errors.extend(fp_errors)`，一旦本地安装版本滞后于平台新算子/新参数，会硬阻断合法表达式。
- **修复方案**：
  - 若保持 `advisory` 定位：将 `errors.extend(fp_errors)` 改为 `warnings.extend(fp_errors)` 并打 `logger.warning(...)`，不阻断执行。
  - 若希望可配置：通过 `settings.yaml` 增加 `expression_gate.fastplus_strict: false`（默认 `false` 仅告警）。

---

## 4. 回归测试用例补充清单（追加至 `tests/test_forum_wheels.py`）

修复完成后，请在 `tests/test_forum_wheels.py` 中补充以下 8 个针对性回归用例，确保不再退化：

1. **`test_genius_net_impact_distinct_ops_and_veto`**
   - 构造包含中缀运算（`rank(a - b) / rank(c)`）的表达式，验证 `distinct_ops` 正确计入 `subtract`、`divide` 且 `rank` 只计 1 次。
   - 构造触发 `LOW_FEE_CUSHION` 的候选 Alpha，验证 `rank_payout` 将其降级（不进入 Tier A）且 `preflight_check_alpha` 拦截提交。
2. **`test_handoff_counts_power_pool_with_underscore`**
   - 向测试 DB 的 `os_alphas_pnl` 插入 `alpha_type = 'POWER_POOL'` 的记录，验证 `build_handoff_summary` 返回的 `os_counts["ppa"] == 1`。
3. **`test_prod_corr_lock_headers_and_no_overwrite_future_slot`**
   - 测试 `x-ratelimit-remaining` 和 `retry-after` 响应头能正确解析。
   - 模拟进程 A 已预约 `now + 120s` 的锁文件，进程 B 调用 `update_from_headers` 计算出 `now + 20s` 时，验证锁文件时间戳未被调早。
4. **`test_ingest_hypothesis_custom_templates_dedup`**
   - 构造 `templates=["custom:ai_1"]` 且 `custom_templates=["rank(close)"]` 的输入，验证编译后只展开 1 次而非 2 次。
5. **`test_mwis_blocks_negative_mirror_correlation`**
   - 构造两个得分很高但相关性为 `-0.95` 的候选 Alpha，验证 `mwis_orthogonal_select` 与 `greedy_orthogonal_select` 最多只选其中 1 个。
6. **`test_quota_today_ny_timezone_dst_switch`**
   - 分别 Mock 美东冬令时（12 月 UTC 04:30 = 北京时间 12:30）与夏令时（7 月 UTC 03:30 = 北京时间 11:30），验证 `QuotaGuard.today()` 均返回正确的美东业务日期。
7. **`test_canary_patch_restores_partial_tag_loss`**
   - 模拟原标签 `["tagA", "tagB"]`，PATCH 后仅剩 `["tagA"]`，验证自动触发补回 `["tagA", "tagB"]`。
8. **`test_relay_feedback_ignores_error_and_null_sharpe`**
   - 向测试 DB 插入 1 条 `status='ERROR', sharpe=None` 记录与 1 条正常高分记录，验证 `build_relay_session_feedback` 忽略报错记录，不拉低模板均分。

---

## 5. 最终验收命令

全部修改完成后，在项目根目录执行以下命令确认零报错：

```bash
pytest tests/test_forum_wheels.py -v
pytest tests/ -q
```