# DEU `model` 域 — 结论性知识（canonical）

> 来源：`DEU_Model_交接与知识沉淀_20261201.md` 三拆分之一（Step 0）。
> 原则：只记结论与硬约束；流水账/进程快照已弃，套路证死见 `.agents/skills/wqb-repair/references/dead-paths.md`，有效骨架见 `knowledge/templates/verified_skeletons.md`。

## 1. 硬约束（不可违反）

- 严禁调用/实现 `submit_alpha`；过审因子一律 `PENDING_REVIEW`，唯一提交出口是人工确认台。
- 不提交密钥；不改 `wqb_state.db` schema；批量回测按 `core/batch_policy.py` 弹性窗口（单区默认 2~10、GLB 上限 4~5，绝不单条；重构后每批 8 式、GLB 4 式/批），旧 Exact-4 已废弃；90 天禁用字段表；300 秒跨进程 ProdCorr 锁。
- 解释器固定 `./.venv/Scripts/python.exe`（系统无全局 python）；`WQBAdapter(config=cfg, storage=storage)` 必须关键字传参，`SimResult` 利润率属性是 `margin_bps`。

## 2. 收益杠杆（已验证结论）

- Value Factor = 个体 OS 质量 × 经济学假说分散度 × 独特性（低 SelfCorr + 低 ProdCorr）。重复提交同家族微调不增收；5~8 个真正正交家族（两两 SelfCorr ≤ 0.50、PC < 0.55、Margin 20~40bps）为最优。
- PC 降维两真杠杆：① 稀疏门控改变持仓集合 `trade_when(cond, MAIN, nan)`；② 外层分布重塑 `quantile(gaussian)` + `rank`/`group_rank`。
- 去拥挤用非对称乘法 `MAIN*(1-k*rank(crowding))`，优于线性相减；保留非拥挤股方向性、压零拥挤股。
- DEU 专属：Core+Satellite（CORE 经 `zscore(group_neutralize(winsorize(core,std=4), bucket(rank(cap),range='0.1,1,0.1')))`，SATELLITE 经 `zscore(group_rank(satellite,subindustry))`，实装用 `add`/`rank` 无常数权重合成）配 `FAST` 中性化，论坛 TOP500 实证有效。
- ATOM 单数据集（纯 `predictive_starmine`）免严苛 IS_LADDER_SHARPE，天然 30~39bps Margin / 6~8% 低换手；Sharpe/PC/2Y/Sub-Universe/Margin 是同一旋钮的耦合读数，禁止单参数硬凑。
- 金字塔红利：DEU/D1/model 1.8x、D0/model 1.9x；DEU OS 因子为 0，提交高分散 DEU/model 组合可解锁新金字塔且对 USA 存量 OS 近零 SelfCorr。Genius 考核 operatorAvg（结构精炼、算子无冗余）与 fieldAvg（字段不重复堆砌）。

## 3. 已验证家族（官方 ZERO-FAIL + PC<0.70，历史快照）

- F1 `model216` FY1 修正 + Starmine 90d/14d + 12M EBITDA + 估值 − 拥挤：峰值 `88GjZ9Om`(Sh2.27/PC0.63)、`GrQbxOQJ`(Sh2.26/PC0.59)，低 PC `A1LNpWmw`(Sh2.00/PC0.48)。
- F3 纯 `predictive_starmine`：`QPWbgb5G`(Sh2.26/Mgn31.3bp/PC0.65)、`omPL0g9l`(Sh2.18/Tvr5.8%/Mgn38.9bp/PC0.63)。
- F2 零 model216、10 年历史（MALTA+model109 3M EPS+Starmine−拥挤）：`P0P2AxEq`(Sh1.83/PC0.52)。
- F5 Merton 结构信用（零 model216/零 model250）：`xAl3lMGl`(Sh1.58/PC0.60)。
- 核心三家族两两 SelfCorr 0.516~0.588（≤0.60）；Stage 03（decay/truncation 平台、Sign-Only 留存 64%~81%）全过。

## 4. 执行事实（备忘）

- `evaluate_ra_checks(res.checks or [])` 返回 3 元组 `(fail_cnt, failed_checks, diag_warns)`。
- 相关性必须基于日增量收益（`.diff()`），复用 `wqb_harness.core.local_corr`，严禁对累计 PnL 算相关性。
- 历史报告：`wqb_harness/reports/deu_model_human_review_report.md`。
- 平台数据事实（卡点 #10）：DEU 宇宙**无 `pv1` 基础字段**（`close/volume/vwap` 在 DEU 不可直接用）；价格/量能代理改用 `ibes` 等可用字段，避免在 `precheck` 阶段被字段目录判为虚构字段。
