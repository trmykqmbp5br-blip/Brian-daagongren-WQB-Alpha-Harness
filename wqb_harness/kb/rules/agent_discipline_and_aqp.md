# 防漂移、止损与 AQP 描述

## 1. 算子探针纪律
- 算子无“安全/危险”之分。不熟的算子先查 `data/operators_registry.json`，
  再用**单腿探针**确认量纲与方向。
- 一批探针里要求 `算子形态 N >= 3`（三种不同算子形态，而不是同一算子换窗口）。
- 连续 3 批 `N = 1`（且不是冲击近门槛的攻坚批）-> **强制更换主算子族**。

## 2. 五档流转状态机（`core/gates.py:classify_next_round_action`）
一条模拟结果只落**第一个**命中的档，高档指标永不为低档开脱；`alpha-index.tsv -> next_action`
与 `wqb brief -> next_actions` 都读这里，不要再在别处重新推阈值。

| 档 | 判定（D1；D0 括号内） | 下一步 |
| :--- | :--- | :--- |
| `DROP_HARD` | 厂字平尾 / 死因子 / `UNITS` / 换手<1% / 集中度>50% | 直接淘汰 |
| `DROP_WEAK` | `|Sharpe|<0.60`（D0 <0.90） | 淘汰；**仅当 ≥4 个算子族全弱**才计入字段证死 |
| `NEXT_ROUND_DIAGNOSE` | `0.60≤|Sharpe|<0.80` 或 `Sharpe≤-0.80`（D0 0.90–1.15） | Universe→中性化→Decay 单变量遍历，≤8 腿（独立诊断账本） |
| `NEXT_ROUND_REPAIR` | `Sharpe≥0.80` 且 `Fitness≥0.45`，未达晋级线 | `|corr|≤0.50` 去重后 `--mode repair`，≤2 轮 / ≤16 腿；2 轮 0 达标即 `REPAIR_EXHAUSTED` |
| `PROMOTE_FULL` | 达 §4.2 晋级线（Sharpe 容差 −0.05） | 动 `audit_reserve` 跑 `wqb sim --upgrade-full` |

**QUICK 报告只判结构性硬伤**（`UNITS` / 集中度>50% / 换手<1%）；平台在 QUICK 下按 RA 标准
打出的 `LOW_SHARPE` 等只决定 `next_action`，`gate screen` 会返回 `verdict=ROUTE` 而不是 `REJECT`。

## 3. 强制分岔（防“继续观察”）
- 每 **100–200 次模拟**必须四选一：①优化现有母本 ②跨轴迭代 ③升阶（换数据集/换区域）
  ④斩线（彻底放弃当前方向）。禁止以“再看看”作为决策。
- **批次级刹车**（把上限抬到 400 腿的唯一安全前提）：`wqb brief -> stall` 按批统计连续无推进轮次——
  连续 **3 批**无 `NEXT_ROUND_REPAIR` 以上候选打 `STALL_WARN`（禁止再调窗口/decay），连续 **5 批**
  打 `FORCE_PIVOT`（必须换字段族或算子骨架）。四选一由这两个计数器触发，不由 AI 自评触发；
  计数只读 `alpha-index.tsv`，不消耗模拟额度。

## 4. Station 3 审计
- 建议采用 **Zero-IS 盲审**：先只审逻辑与量纲是否自洽，再看 IS 指标，
  防止确认偏差把“好看的数字”当成“正确的逻辑”。
- 必须给出 `>= 2` 条对立方风险，并完成**提交前去冗余消融**：
  逐项删除非必要算子/字段，确认删掉后指标不塌，才允许进入 `PENDING_REVIEW`。

## 5. AQP 描述（占评分 80%）
按三段式写，且**不按 IS Sharpe 排序参赛作品**：
1. **匹配**：字段 -> 算子 -> 参数理由 -> 方向（为什么这个字段该用这个算子）。
2. **唯一性**：与已有 alpha / 大会常见做法的差异点。
3. **假设三段式**：谁在犯错 / 为何没人套利掉 / 多久会被修正。
