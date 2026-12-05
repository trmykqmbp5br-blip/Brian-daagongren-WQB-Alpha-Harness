# 已验证表达式骨架与高赞模板库（全区域 / 全通道共享）

> 用途：`wqb-generator`（探索批 5 模板槽位）与 `wqb-repair`（症状手术）优先复用；已彻底剔除旧 DEU `model` 遗留骨架，仅保留跨区实证或已提交 OS 的高信噪比结构。
> 晋升纪律：新骨架必须通过 `0-FAIL + PC < 0.70` 或人工审核后方可追加，禁止按自动命中次数计分（[Post 45114599894679](https://drive.google.com/file/d/1alBsx0LLd5pd5tWs0b52cvfkJE_JVQr9/view?usp=drivesdk)）。

---

## 一、核心通用骨架（S1–S12，跨区域/攻坚主干）

### S1 — 跨源 Rank 乘积去相关（双库 RA 逃生首选）
- 来源：[Post 44462356063895](https://drive.google.com/file/d/1VrNyCrQrUTssDZ1hXNZiluBTcj9f2bA4/view?usp=drivesdk)
```text
group_neutralize(rank(A) * rank(B), densify(industry))
```
- 适用：纯 ATOM 连续 2 批卡 `LOW_2Y_SHARPE` 触发逃生阀时，引入第 2 互补非 `pv1` 数据集在 rank 空间融合，解锁 7Y/10Y `IS_LADDER_SHARPE` 并同步降 SC/PC。

### S2 — 双重分组标准化救 Robust 比例（多国宇宙实证）
- 来源：[Post 42692435210903](https://drive.google.com/file/d/18Xjnpg_PD1M55f0EPAQp2-M7pSUuDzBA/view?usp=drivesdk)
```text
winsorize(
  group_zscore(
    ts_sum(ts_rank(group_zscore(ts_backfill(F, 252), country), 20, constant=1), 20),
    country
  ),
  std=2.7
)
```
- 实证：ASI `MINVOL1M` 将 Robust/IS 比例从 `0.849 (FAIL)` 抬至 `0.905~0.927 (PASS)`；单国市场将 `country` 退化为 `sector`/`industry`。

### S3 — 稀疏事件「慢净买 + 快脉冲」双腿（专治集中度）
- 来源：[Post 43217947413143](https://drive.google.com/file/d/1j6BLz82oXqK1MWnegTfvJ3ZfOXUQIjOb/view?usp=drivesdk)
```text
slow_net = ts_mean(ts_backfill(BUY, 20), 66) - ts_mean(ts_backfill(SELL, 20), 66);
fast_buy = ts_mean(ts_backfill(BUY, 20), 40);
normalize(add(rank(slow_net), rank(fast_buy)), useStd=true, limit=0.75)
# settings: neutralization=STATISTICAL, decay=0, truncation=0.08
```
- 实证：AMR/INSIDERS 将 `CONCENTRATED_WEIGHT` 从 `50.8% FAIL` 修至 `PASS`，10 年 Sharpe 全正。

### S4 — 脉冲保峰 + 组内相对化 + 重尾凸性（ASI/KOR 迁移实证）
- 来源：[Post 43195847866007](https://drive.google.com/file/d/1NRXYwbziJXPjfMCEpDEE-YP1uh6DvvV7/view?usp=drivesdk)
```text
signed_power(
  if_else(
    rank(cap) < 0.85,
    quantile(group_rank(ts_max(SCORE, 11), group_cartesian_product(country, sector)), driver='cauchy'),
    0
  ),
  1.4
)
# 注意：含 cap 属双数据集 RA，严禁用于 PURE_ATOM；单国市场将 group 退化为 sector
```

### S5 — 金字塔点亮轻量外挂（EARNING / RISK）
- 来源：[Post 36567313820567](https://drive.google.com/file/d/1rTAtN3MzXFnvhglU8AWdkKyIzouIni4j/view?usp=drivesdk)
```text
# 点亮 EARNING 塔（财报前清仓避跳空）
trade_when(1, ATOM_SIGNAL, ern3_next_interval < 5)

# 点亮 RISK 塔（对多因子风险库正交）
vector_neut(ATOM_SIGNAL, RISK70_FIELD)
```
- 适用：已有强 ATOM 信号需点亮空白金字塔，或 PC 卡在 `0.70–0.72` 临界点；注意会解除单库 ATOM 身份。

### S6 — SuperAlpha JPN 553 组合模板
- 来源：[Post 43899890201111](https://drive.google.com/file/d/1NR7r5g35CAvOQnpwHEZQvMxXKWKYMDE6/view?usp=drivesdk)
```text
# region=JPN, universe=TOP1600, delay=1, neutralization=STATISTICAL, decay=6~8, selectionLimit=300
# selection:
not(own) && (prod_correlation<0.50 && prod_correlation>0.44)
&& (operator_count<7 && operator_count>2)
&& (self_correlation<0.20 && self_correlation>0.05)
&& not(in(datacategories,"analyst")) && not(in(datacategories,"model"))
# combo:
combo_a(normalize(alpha), nlength=126, mode='algo1')
```

### S7 — 基本面比率「均值锚位移 + 自历史分位」（Δ-因子族，28 组消融实证）
- 来源：[Post 44089095804439](https://drive.google.com/file/d/1YknN4LyVgLM3G39RjYLpcpG-Cc7V7IoX/view?usp=drivesdk)
```text
rank(ts_quantile(ts_av_diff(divide(F, D), 168), 56, driver='gaussian'))
# settings: INDUSTRY, decay=10, truncation=0.05；窗口比 N:M ≈ 3:1（84/28、168/56、252/84）
```
- 实证：GBR/TOP700 静态 `rank(EBITDA/EV)` Sharpe 仅 0.53、单独位移 0.71、单独自历史分位 0.95，耦合后跳至 **2.71**。利润/现金流类分母配 EV，股息/归母净利分母配市值。

### S8 — 异构双源「慢变量 + 快变量」时空对偶对称加和（防乘法空头误杀）
- 来源：[Post 44147814648215](https://drive.google.com/file/d/10zBgLTLn2gzUio_6gu1_nQ-6Z3ICgQ9-/view?usp=drivesdk)
```text
ts_decay_linear(
  group_neutralize(
    add(
      ts_zscore(SLOW_SIGNAL, 252),
      ts_zscore(FAST_SIGNAL, 66)
    ),
    industry
  ),
  3
)
```
- 实证：IND TOP500 已提交 OS（`GrOXE7YP`），Sharpe 2.39 / Fitness 2.01 / Turnover 15.9% / Margin 14.2bps / PC 0.6524。解决了 `rank(A)*rank(B)` 导致的空头端坍塌，并用 252d 慢变量（如机构持仓）+ 66d 快变量（如分析师修正）把单腿 0.8339 的拥挤 PC 压进安全线。

### S9 — 信号 × (1 - 拥挤度) 非对称注意力加权（IND/MEA 双 OS 实证）
- 来源：[Post 44407399725719](https://drive.google.com/file/d/18zt_zVd7ruREAcSMQdNM-XFd3jF4o9H2/view?usp=drivesdk)
```text
-normalize(MAIN_SIGNAL) * (1 - ts_rank(CROWDING, 180))
# 或拥挤度改用 group_rank(CROWDING, subindustry)；settings: MARKET, decay=3~7
```
- 实证：IND 基本面×机构拥挤度（`ZYWlaE3Q`）Sharpe 2.52 / Fitness 2.56 / Margin 20.6bps；MEA 分析师下调×(1-上调热度)（`88OJ3ek7`）Sharpe 1.59 / Turnover 4.4% / Margin 43.1bps。
- 红线：拥挤度必须转成 `[0, 1]` 有界排名，严禁直接用含负值的裸 `zscore`。

### S10 — 情绪-收益相关性错位（含动量对冲项，IND 4 条 OS 实证）
- 来源：[Post 44406909668631](https://drive.google.com/file/d/1pLvBaXHdGuGxqirt1HG6O-EyTXqaxWSz/view?usp=drivesdk)
```text
# 轻量相关性减动量版（78nmnZbZ: Sharpe 2.46 / Fitness 2.21 / Margin 17.8bps / 回撤 5.3%）
group_neutralize(
  winsorize(-ts_corr(ts_backfill(SENT, 250), returns, 126) - ts_zscore(returns, 126), std=3),
  subindustry
)
# settings: STATISTICAL/INDUSTRY, decay=20

# 极简离散度 4 算子版（qM65aPeA: Sharpe 1.75 / TO 8.3% / Margin 28.2bps）
signed_power(ts_corr(winsorize(SENT_HIGH - SENT_LOW, std=3), returns, 126), 2.5)
```
- 机理：`-ts_zscore(returns, 126)` 是关键动量对冲项，省掉会退化成纯反转导致 PC 飙升。

### S11 — 模型不确定性 / 分歧度年度偏离（GLB 三区全过）
- 来源：[Post 43805658109463](https://drive.google.com/file/d/1zfBmisrNjZ6i5Ys0fEaP0wkBPcqgGXm2/view?usp=drivesdk)
```text
ts_av_diff(ts_min_max_diff(UNCERTAINTY_OR_SPREAD, 252), 252)
# settings: SUBINDUSTRY, decay=200, truncation=0.06
```
- 实证：GLB `MINVOL1M` Sharpe 2.49 / Fitness 1.96 / 2Y 3.17 / Margin 24.4bps / TO 6.34% / PC 0.63 / SC 0.50，Risk-Neutralized 后 Sharpe 升至 3.21（AMER/EMEA/APAC 三区全过）。`UNCERTAINTY_OR_SPREAD` 可换为预测分布宽度、分析师离散度或模型置信度。

### S12 — 财报/事件情绪「峰值回差 + 换手自适应」（EUR 单字段 ATOM 已交 OS）
- 来源：[Post 43836589723287](https://drive.google.com/file/d/1eXTUcgfPcemSwnENtf7s_0dmWSihL9Dm/view?usp=drivesdk)
```text
-group_normalize(
  ts_target_tvr_hump(
    ts_max_diff(ts_backfill(SENT, 75), 620),
    lambda_min=0, lambda_max=1, target_tvr=0.07
  ),
  sector
)
# settings: SUBINDUSTRY, decay=2, truncation=0.02, maxTrade=OFF
```
- 实证：EUR `TOP2500` 已提交 OS（`O0rM668p`），Sharpe 1.69 / 2Y 2.24 / Margin 19.95bps / PC 0.6734 / SC 0.2675。

---

## 二、高赞专用模板摘抄（T1–T6，按赛道与算子族速查）

### T1 — 分析师预期慢扩散双排名 / SUE 标准化意外（跨 4 区 10 条 OS）
- 来源：[Post 44407240513303](https://drive.google.com/file/d/1uiZnpOy4x63Srrxz4YWMcxcqJxIuh4mO/view?usp=drivesdk)
```text
# 接口 A：慢扩散漂移（Vk0vo2wG: IND Sharpe 1.92 / TO 4.2% / Margin 46.2bps，Decay=66）
rank(ts_rank(ts_delta(ts_backfill(EST_FIELD, 66), 44), 378))

# 接口 B：标准化意外（om2J3wPm: IND Sharpe 1.92 / Fitness 1.72 / Margin 16bps，CROWDING）
group_neutralize(ts_delta(EST_FIELD, 8) / ts_std_dev(EST_FIELD, 21), market)
```
- 约束：仅用于会被修正的预期字段（`star_*` / `anl*`），勿套已实现财务科目；正反方向逐字段实测。

### T2 — 分析师同口径结构差（FY2−FY1 / 利润−收入）
- 来源：[Post 43524498271895](https://drive.google.com/file/d/1c8bXQ-n7r2D0KyD47fHHuBudH7edjiGc/view?usp=drivesdk)
```text
quantile(
  group_zscore(ts_backfill(FIELD_A, 252) - ts_backfill(FIELD_B, 252), sector),
  driver='cauchy'
)
```
- 约束：`FIELD_A` 与 `FIELD_B` 必须同数据集、同口径、同单位、仅差一个经济维度（如 `FY2 - FY1`、`profit_surps - sales_surps`、`increase - decrease`）。

### T3 — 跨数据集信源对减法（0-TS 极简低换手，USA OS PROD≈0）
- 来源：[Post 43835589696535](https://drive.google.com/file/d/1Be-JOuHYgjpGfZ67dI06jsqx0PNjupRg/view?usp=drivesdk)
```text
rank(EXPECTATION_A) - rank(CONSTRAINT_B)
# 实例：rank(anl4_capex_flag) - rank(assets / liabilities_curr)
# settings: SUBINDUSTRY, decay=6, truncation=0.08 -> Sharpe 1.69 / Fitness 1.26 / TO 2.89%
```
- 约束：A 与 B 必须来自不同数据集且更新节奏错开（事件型预期 − 季频约束）；天然压低换手率到 0.125 地板下白拿 Fitness。

### T4 — 残差类字段「短平滑替代长回填」（KOR 全过，PC 0.62 / SC 0.18）
- 来源：[Post 43957743347607](https://drive.google.com/file/d/1pX3TobWUDo4ccHf19aBfG5TIgMJISECA/view?usp=drivesdk)
```text
group_normalize(-ts_rank(ts_decay_linear(RESIDUAL_FIELD, 4), 5), market)
# settings: CROWDING, decay=128, truncation=0.02 -> Sharpe 1.98 / Fitness 1.80 / 2Y 2.52
```
- 机理：高时效残差字段用长 `ts_backfill(126)` 会引入陈旧值，改短 `ts_decay_linear(4)` 并去掉 `ts_rank` 外的 `signed_power` 反而大幅提分。

### T5 — 新闻状态 `group_scale` 有界映射（IND News 40/40 邻域全过）
- 来源：[Post 44844748922263](https://drive.google.com/file/d/11S-AV04M5zC8-OaDrtt3zxwMFQZ9_30h/view?usp=drivesdk)
```text
r = ts_median(ts_backfill(NEWS_FIELD, 5), 124);
signed_power(min(max(group_scale(r + ts_delay(r, 5), sector) - 0.65, -0.2), 0.3), 0.5)
# settings: CROWDING, decay=0, truncation=0.02, maxTrade=ON -> Sharpe 2.17 / Margin 31.87bps / PC 0.5453 / SC 0.2402
```
- 机理：先形成中位数状态再合成（不可换序）；`group_scale` 保留组内相对距离，不可随意替换成 `group_rank`（对照 0/8 通过）。

### T6 — `trade_when` 三向开关门控 & Tiger 双字段回归
- 来源：[Post 41721175550103](https://drive.google.com/file/d/17eA9es2fDLs7S9cGfMSaYIdsU4Gfzhk2/view?usp=drivesdk) / [Post 42683370522775](https://drive.google.com/file/d/1nsZJ_kreKkTL10u2AoAD6zHBwjdO2W-Z/view?usp=drivesdk) / [Post 43583360612119](https://drive.google.com/file/d/1Zs4dwbAxu19Knm38ZHQv2jf9ZJFiq3r7/view?usp=drivesdk) / [Post 44506894471063](https://drive.google.com/file/d/1h6h7oy1y6bhmvdLh5YWgjYpMWujEg3ta/view?usp=drivesdk)
```text
# 1) 事件保鲜期开关（过期自动平仓，防僵尸仓位）
D = days_from_last_change(EVENT);
trade_when(D < 30, SIGNAL, D > 30)

# 2) 波动率护栏 + 行业中性化（剪掉低信噪比噪声期）
group_neutralize(trade_when(rank(ts_std_dev(returns, 66)) > 0.3, SIGNAL, -1), subindustry)

# 3) 非对称极值建仓与止盈平仓（z 退出优先级最高，与 x 互斥）
trade_when(ts_zscore(FIELD, 20) < -2, SIGNAL, ts_zscore(FIELD, 20) > 1)

# 4) Tiger 双字段时序回归（4,908 次对照验证；注意 rettype=6 为 R^2 非残差标准差）
ts_regression(ts_zscore(A, 500), ts_zscore(B, 500), 500)
```

---

## 使用纪律
- 落地前必过 `wqb precheck`；非 PPA 槽强制满足 `ops > 8 或 fields > 3`（除非 `--allow-ppa-dual` 或 `delay == 0`）。
- 探索批强制 `5 模板 + ≥3 裸信号原创`，且批内不同骨架 ≥4 种，严禁 8 式全部套用同一骨架换参。
- 借结构不抄原字段：换到不同区域或数据集时，需按 [Post 43966953295511](https://drive.google.com/file/d/1ayv20Wj6SCNZn_OlXB8rcMew1cFKLJst/view?usp=drivesdk) 核对信息源覆盖率、加工链适用性与区域设置适配。

- S13 — model-uncertainty tight-gate + FAST (GLB three-region pass): trade_when(ts_rank(ts_std_dev(SPREAD,120),252)>0.7, ts_av_diff(ts_min_max_diff(SPREAD,252),252), -1) where SPREAD = 5th_q - 1st_q of the SAME model distribution. settings: GLB/MINVOL1M D1, FAST, decay=20, truncation=0.04. Measured d5Y5wlWJ: Sharpe 2.70 / Fitness 1.39 / AMER 1.27 / EMEA 1.08 / APAC 2.44 / prod_corr 0.4375; only LOW_2Y_SHARPE 1.54 misses the 1.58 limit by 0.04. The tight gate is what buys the PC headroom (0.33-0.44 vs 0.81 for the untightened core); FAST + low decay is what rescues EMEA.

- S13 (FINAL, all gates open) — model-uncertainty tight-gate: trade_when(ts_rank(ts_std_dev(SPREAD,120),252)>0.7, ts_av_diff(ts_min_max_diff(SPREAD,252),252), -1) where SPREAD = 5th_q - 1st_q of the SAME model distribution. settings: GLB/MINVOL1M D1, neutralization=COUNTRY, decay=60, truncation=0.05. Measured XgVgPpw0: screen PASS + end_gate PASS + prod_corr PASS(0.5771); Sharpe 2.41 / Fitness 1.32 / 2Y 2.74 / AMER 1.38 / EMEA 1.38 / APAC 1.85, zero FAIL. Progression that matters: STATISTICAL+d100 gave Sh1.63 with EMEA/APAC warnings; FAST+d40 gave Sh2.70 but 2Y 1.54 (missed by 0.04); COUNTRY+d60 fixed the 2022 regime dive (2Y 2.74) AND lifted EMEA to 1.38. So: FAST buys PC headroom, COUNTRY+slow decay buys 2Y/EMEA.
