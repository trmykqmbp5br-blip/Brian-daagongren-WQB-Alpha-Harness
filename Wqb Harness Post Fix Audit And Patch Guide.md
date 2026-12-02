# wqb_harness 改动复核与新 Bug 修复方向

**复核范围**：2026-12-02 同步批次的 39 个变更文件（32 个 `.py`、`config/settings.yaml`、`AGENTS.md`、`kb/rules/` 全套 5 个分册）。  
**静态检查结果**：全部 32 个 Python 文件 AST 语法 0 报错、`config/settings.yaml` 解析正常；共检出 **5 个新引入的真实 Bug**（含 2 个 `NameError` 崩溃、1 个 GLB 8-slot 拒收、1 个 SelfCorr 门禁误杀、1 个分批边界缺陷）和 **2 处非阻塞细节建议**。

## 1. 必须优先修复的 5 个新 Bug

### Bug 1（P0 / 崩溃）：`ingest_evolve_task` 漏定义 `min_batch_size`

- **位置**：[`pipelines/auto_evolve_payout.py`](https://drive.google.com/file/d/13LEaM3DHnKDxqv2aIH0hOChGzUyM3zZK/view?usp=drivesdk) 第 1157 行
- **根因**：`min_batch_size = batch_bounds(full_cfg, region)[0]` 只定义在前面的 `build_evolve_wave`（第 615 行），而在 `ingest_evolve_task`（第 1071 行起）中未定义，第 1157 行直接传入 `chunk_expressions(..., min_size=min_batch_size)`。
- **影响**：只要 `ingest-evolve` 存在任意 Rule A 或 Rule B 候选，立即抛出 `NameError: name 'min_batch_size' is not defined`。
- **修改方向**：在 `ingest_evolve_task` 进入 Rule A/B 打包前补齐定义（按 `reg_u` 读取）：

```python
min_batch_size = batch_bounds(full_cfg, reg_u)[0]
```

### Bug 2（P0 / 崩溃）：`web/server.py` 未定义 `logger` 导致异常处理二次崩溃

- **位置**：[`web/server.py`](https://drive.google.com/file/d/1HbSSdmyBqXOAwsavIhQKm0aq0zKwiKgR/view?usp=drivesdk) 第 190 行、第 214 行
- **根因**：文件顶部仅 `import logging`（第 12 行），未声明模块级 `logger`，但在自动认证异常（第 190 行）和数据集目录拉取异常（第 214 行）分支中调用了 `logger.warning(...)`。
- **影响**：只要 Web 控制台自动连接 BRAIN 失败或拉取 `/data-sets` 报错，异常处理分支会直接抛 `NameError: name 'logger' is not defined`，导致接口返回 500。
- **修改方向**：在文件顶部 `import` 区域下方补齐：

```python
logger = logging.getLogger("wqb_harness.web_server")
```

### Bug 3（P0 / GLB 必踩）：`ingest_evolve_task` Rule C 未按区域批上限拆批

- **位置**：[`pipelines/auto_evolve_payout.py`](https://drive.google.com/file/d/13LEaM3DHnKDxqv2aIH0hOChGzUyM3zZK/view?usp=drivesdk) 第 1272–1285 行
- **根因**：Rule C 将单个母本的全部 `slot_exprs` 直接塞进 1 个 `make_batch(...)`。非 GLB 区域上限为 10，跑 3+1（4 槽）或 6+2（8 槽）都合法；但 **GLB 上限为 5**，一旦 GLB 跑 6+2 进化，会产出 1 个 8 条表达式的 batch，下游 `load_wave_batches` 与 `WQBAdapter` 会直接以 `ValueError / BatchSizeError: expected 2..5 expressions for region GLB, got 8` 拒收。
- **修改方向**：Rule C 写入 `batches` 前按 `batch_bounds(full_cfg, reg_u)` 的 `max_size`（或 `resolve_batch_size(full_cfg, reg_u)`）做索引切分，确保 `slot_exprs`、`slot_metas`、`parent_alpha_ids_per_item` 同步拆成合规子批（如 GLB 的 8 槽自动拆成 `5 + 3`）：

```python
c_min, c_default, c_max = batch_bounds(full_cfg, s_obj.region)
c_groups, _ = chunk_expressions(
    list(range(len(slot_exprs))), min(c_default, c_max), min_size=c_min
)
for idx_group in c_groups:
    if len(batches) >= int(max_batches):
        break
    sub_exprs = [slot_exprs[j] for j in idx_group]
    sub_metas = [slot_metas[j] for j in idx_group]
    batches.append(
        make_batch(
            sub_exprs,
            s_obj,
            str(mother["dataset_id"]),
            rule=r_label,
            producer="ingest_evolve",
            envelope_id=envelope.task_id,
            envelope_sha256=envelope.envelope_sha256,
            source_alpha_ids=[presc.parent_alpha_id],
            parent_alpha_ids_per_item=[[presc.parent_alpha_id] for _ in sub_exprs],
            optimization_meta_per_item=sub_metas,
        )
    )
    rule_counts[r_label] = rule_counts.get(r_label, 0) + 1
```

### Bug 4（P1 / 逻辑错误）：SelfCorr 门禁在 `payout_ranker` 误用提示线 `0.45`，在 `alpha_submitter` 漏传退回 `0.70`

- **位置**：
  - [`pipelines/payout_ranker.py`](https://drive.google.com/file/d/1ZyfXLG9N_wnHLSUmNn2epEUyHxvyvq8B/view?usp=drivesdk) 第 452、569 行
  - [`pipelines/alpha_submitter.py`](https://drive.google.com/file/d/14X-Dd9bhI7YBhXBkOpdRuaonpH220XtE/view?usp=drivesdk) 第 209 行
- **根因**：[`config/settings.yaml`](https://drive.google.com/file/d/1qKfXLPBEOpHQ_ljlVPfMNtqADfwEcvyT/view?usp=drivesdk) 与 `core/corr_policy.py` 明确定义：`family_strategy.self_corr_hard_max = 0.50` 是准入硬上限，`self_corr_strict_max = 0.45` 仅作提示不强制。
  - `payout_ranker.py` 把 `self_corr_strict_max`（0.45）传给了 `evaluate_genius_net_impact(..., self_corr_hard_max=...)`，会把 `0.45 <= self_corr < 0.50` 的合规候选硬否决（`SELF_CORR_VETO`）并降出 Tier A。
  - `alpha_submitter.py` 调用 `evaluate_genius_net_impact` 时只传了 `pc_hard_max`，漏传 `self_corr_hard_max`，默认退回到 `0.70`，导致排序与提交两处门槛互相打架。
- **修改方向**：
  - `payout_ranker.py`：传入 `self_corr_hard_max=self_corr_hard_max_fn(full_cfg)`（若用户通过 CLI `--max-pair-corr` 显式覆盖，也可统一跟 `max_pair_corr` 对齐）；`self_corr_strict_max` 仅用于报告提示或 warning，不参与硬 veto。
  - `alpha_submitter.py`：从 `core.corr_policy` 导入 `self_corr_hard_max`，调用 `evaluate_genius_net_impact` 时显式传入 `self_corr_hard_max=self_corr_hard_max(full_cfg)`。

### Bug 5（P1 / 边界漏洞）：`chunk_expressions` 在 `size=2` 时可产出单条批或死循环

- **位置**：[`core/batch_policy.py`](https://drive.google.com/file/d/1hwjV9nyaMP0sw_Dtv0Ht9mA1iyp1Dnuc/view?usp=drivesdk) 第 122–127 行
- **根因**：尾批借位逻辑 `if 0 < tail < floor: take -= floor - tail` 未校验借位后 `take` 是否仍满足 `>= floor`。
  - 默认 `size=10 / 5, floor=2` 时安全（`take` 至少为 9 或 4）。
  - 但若配置或动态预算把 `size` 压到 `2` 且输入 `3` 条表达式，`take` 会被减成 `1`，切出 `[1, 2]`（直接违反禁止单跑红线并触发 `BatchSizeError`）；若 `size=1, floor=2, left=2`，`take` 变为 `0` 会直接死循环。
- **修改方向**：加上下限保护，借位会导致当前批低于 `floor` 时不借位，把剩余元素按原设计返回给 `remainder`：

```python
if 0 < tail < floor and take - (floor - tail) >= floor:
    take -= floor - tail
```

## 2. 两处顺手可修的非阻塞细节

1. **Dry-Run 适配器签名与上限对齐** — [`pipelines/run_phase2.py`](https://drive.google.com/file/d/1FBFtSL6poQSiam4hMkzoY4dsOfGEyt3-/view?usp=drivesdk) 第 79、138 行
   - 第 79 行 `DryRunWQBAdapter.submit_multi_simulation` 当前用 `resolve_batch_size(self.cfg, region)`（默认批大小）当上限校验，建议改用 `batch_bounds(self.cfg, region)` 的 `(min_size, _, max_size)`，与真实 `WQBAdapter` 保持一致。
   - 第 138 行 `DryRunWQBAdapter.mark_alpha_blue(self, alpha_id: str, description: str)` 补齐关键字参数 `*, i_authorize_color_write: bool = False`，防止单测按真实 `WQBAdapter` 签名调用时抛 `TypeError`。
2. **症状优化器统一改用 `chunk_expressions`** — [`pipelines/symptom_optimizer.py`](https://drive.google.com/file/d/142Ttr24CnvB6unf8j8lsJLcWve9ley0x/view?usp=drivesdk) 第 736–745 行
   - 当前 `range(0, needed_sims, batch_size)` 在默认 `4/8` 槽 + `GLB=5 / 非GLB=10` 下恰好安全（GLB 8 -> `5+3`），但若未来配置 `batch_size=7` 会切出 `7+1` 触发单条拒收。改为直接调用 `chunk_expressions(repaired_exprs, batch_size, min_size=MIN_BATCH_SIZE)` 可一劳永逸。

## 3. 原定需求与额外修复核验总表

| 编号 | 目标要求 | 核验状态 | 关键文件与核验结论 |
| :--- | :--- | :--- | :--- |
| **P0-1** | `submit_ledger` 改为全账户计数 + 美东日 + `ON CONFLICT` + `200/201` 未确认标 `AMBIGUOUS` | 通过 | [`core/storage/submit.py`](https://drive.google.com/file/d/102rzcZ5IU_3nhDbp47Tr3p_1_VbtQ4Iv/view?usp=drivesdk)、[`pipelines/alpha_submitter.py`](https://drive.google.com/file/d/14X-Dd9bhI7YBhXBkOpdRuaonpH220XtE/view?usp=drivesdk)、[`pipelines/harness_cli.py`](https://drive.google.com/file/d/164nZweDUbQlOVARQ95QmSKvYKYSJeR17/view?usp=drivesdk) 均已落地，CLI `submit-ledger` 已统计全账户 regular 与 super |
| **P0-2** | ProdCorr 24h TTL 过期后由 daemon 自动重排（优先级低于未测）+ 提交强校验 | 通过 | [`pipelines/prodcorr_daemon.py`](https://drive.google.com/file/d/1S-eKV85_7KeAY34hDATdxbOifiYWoGgG/view?usp=drivesdk) 已加 `prod_corr_at < cutoff` 与 `ORDER BY (prod_corr IS NOT NULL) ASC`；`alpha_submitter` 与 [`pipelines/orchestrator.py`](https://drive.google.com/file/d/1jX45OG5no8zYxAmTDN5x7K8NcBeJv9zX/view?usp=drivesdk) 同步校验 TTL |
| **P0-3** | Windows 缺 `tzdata` 时显式报错而非静默回退 UTC | 通过 | [`core/quota.py`](https://drive.google.com/file/d/1go38Q3iPcMD0KIPyxZi7EO2IJTeVHBQC/view?usp=drivesdk) 初始化即调用 `_resolve_zone()` 并输出 `ERROR` 告警 |
| **P1-1** | 废除 Exact-4，改弹性 `2..10`（非 GLB 默认 10、GLB 上限 5，严禁单跑） | 大部分通过（修 Bug 1/3/5） | [`core/batch_policy.py`](https://drive.google.com/file/d/1hwjV9nyaMP0sw_Dtv0Ht9mA1iyp1Dnuc/view?usp=drivesdk)、[`core/wqb_adapter.py`](https://drive.google.com/file/d/1MjulibVmjRLEyJ86IZUQBXzDysj-h5vq/view?usp=drivesdk)、[`pipelines/payout_common.py`](https://drive.google.com/file/d/1jG9wtlYU9txGFPxmZKjw0zDIbu0ilThf/view?usp=drivesdk)、[`pipelines/wave_executor.py`](https://drive.google.com/file/d/1u3MPIn-40W_ZIuizAeyIasIpDwp5-kd3/view?usp=drivesdk) 等均已按实际批长校验、去重与扣额 |
| **P1-2** | `WorkQueue` 消除并发启动竞态 | 通过 | `pipelines/wave_executor.py` 父进程预写 `claim_queue.txt` + `open(..., "x")` 原子创建 |
| **P1-3** | `family_strategy` 全链路生效 | 部分通过（修 Bug 4） | `harness_cli.py`、`mining_brief.py`、`core/gates.py` 已接通；需修 `payout_ranker` 与 `alpha_submitter` 的 `self_corr_hard_max` 错配 |
| **P1-4** | `osmosis_allocator` 未测 PC 折价 + 换手量纲归一 | 通过 | [`pipelines/osmosis_allocator.py`](https://drive.google.com/file/d/1DW3bSEscIZ4Me97BRkBs9q2a-X9it1J2/view?usp=drivesdk) 已接 `pc_missing_discount: 0.5`、`pc_hard_max` 和 `tvr > 2.0` 除 100 |
| **P1-5** | `QuotaGuard` 服务端余量 + Epoch 换算 + `replacement_radar` VF 下滑触发 | 通过 | `core/quota.py` 与 [`pipelines/replacement_radar.py`](https://drive.google.com/file/d/11E7-8feM1cHhhb92imXVhA5fGOh5rlre/view?usp=drivesdk) 均已补齐 |
| **P2-1** | `handoff.py` 排除 `CANCELLED_TIMEOUT` | 通过 | [`pipelines/handoff.py`](https://drive.google.com/file/d/1BXlyieQtzwe9QyrqVgwcUbXJZWHI4EMt/view?usp=drivesdk) 第 137 行已排除 |
| **Agent 重构** | `AGENTS.md <= 3072B` + 提交前去冗余 + 其余下沉 `kb/rules/` | 通过 | [`AGENTS.md`](https://drive.google.com/file/d/1GnKzwivjT7NS4tFbMcFji2VQRQwymLRT/view?usp=drivesdk) 为 **3006 bytes**（20 行），已含去冗余消融与 Lesson 61；[`kb/rules/`](https://drive.google.com/drive/folders/1uUrUT0iHr9BwA16lpea290lv0Doz-siC) 5 个分册完整 |
| **额外修复** | PPA 改为唯一算子 `<=8` + `mark_alpha_blue` 运行时拦截 | 通过 | [`core/op_compressor.py`](https://drive.google.com/file/d/1xIIXrYHbFiLwe11fwE0aobcN-qrU2JE5/view?usp=drivesdk)、[`core/expression_gate.py`](https://drive.google.com/file/d/1W5FGKV7SmInVkdzvOKJhMCaVyn-3uXt9/view?usp=drivesdk)、`quick_promoter.py` 已统一切到 `genius_distinct_ops <= 8`；`wqb_adapter.py` 默认禁写标蓝 |

## 4. 修复后的本地回归测试清单

修完上述 5 个 Bug 后，建议在本地补充并运行以下 5 组 `pytest` 用例后再跑实盘：

1. **`ingest_evolve_task` Rule A/B 回归**：构造包含 Rule A/B 候选的 TaskEnvelope，确认不再报 `NameError: min_batch_size`，且按目标区域批大小正常打包。
2. **GLB 6+2（8 槽位）Rule C 拆批测试**：构造 `region="GLB"` + 8 槽母本处方，确认 `ingest_evolve_task` 输出 2 个 batch（长度分别为 5 和 3），且能通过 `load_wave_batches(..., require_seal=True)` 校验。
3. **`payout_ranker` 与 `alpha_submitter` SelfCorr 区间测试**：构造 `self_corr = 0.48`（介于 `0.45` 提示线与 `0.50` 硬线之间）的候选，确认 `payout_ranker` 保留在 Tier A、`alpha_submitter` 预检放行；再测 `self_corr = 0.52`，确认两边同时硬拒。
4. **`chunk_expressions` 边界测试**：验证 `chunk_expressions(["a", "b", "c"], size=2, min_size=2)` 返回 `([["a", "b"]], ["c"])`（绝不产出长度为 1 的批），且 `size=1, min_size=2` 不会死循环。
5. **`web/server.py` 异常路径测试**：mock `adapter.authenticate()` 抛异常，确认 `adapter_for(dry_run=False)` 正常记录日志并更新 `auth_status`，不抛 `NameError`。
