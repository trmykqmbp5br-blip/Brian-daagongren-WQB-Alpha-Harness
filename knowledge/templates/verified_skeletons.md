# 已验证表达式骨架库（全区域 / 全通道共享）

> 用途：`wqb-generator`（5 模板槽位）与 `wqb-repair` 优先复用；只记已过硬门的结构与适用条件，不记逐日 PnL。
> 晋升纪律：新骨架必须通过 `0-FAIL + PC < 0.70` 或人工审核后方可追加，禁止按自动命中次数计分（Post 45114599894679）。

## 一、DEU `model` 域已验证骨架（自有实测）

### S1 — Core+Satellite + FAST 中性化（DEU TOP500）
```text
add(
  zscore(group_neutralize(winsorize(CORE, std=4), bucket(rank(cap), range='0.1,1,0.1'))),
  zscore(group_rank(SATELLITE, subindustry))
)
# settings.neutralization = FAST（已按 expression_gate 去常数权重）
```
- `winsorize` 仅用一次，不与 `quantile` 叠加。

### S2 — 稀疏门控降 PC（杠杆一）
```text
trade_when(CONDITION, MAIN_SIGNAL, nan)
```
- `CONDITION` 取低拥挤度或近期分析师活跃度，通过改变持仓集合而非微调权重压降 ProdCorr。

### S3 — 外层分布重塑降 PC（杠杆二）
```text
quantile(MAIN_SIGNAL, driver='gaussian')  # 或 driver='cauchy' 配 rank / group_rank
```
- 与 S2 二选一，禁止同式叠满两把武器。

### S4 — 非对称乘法去拥挤
```text
MAIN_SIGNAL * (1 - rank(crowding))  # 或配合 normalize/rank 避免硬常数权重
```
- 保留非拥挤股方向性、压零高拥挤股，优于线性相减。

### S5 — 单数据集 ATOM 纯信号（免 IS_LADDER_SHARPE）
```text
rank(ts_delta(PURE_STARMINE_FIELD, 20))
# 纯 predictive_starmine；DEU D0 亦验证 standalone_rank(ts_backfill(vec_avg(F), 63))
```
- 天然 30~39bps Margin / 6~8% 低换手；严禁混入 `cap/close/returns/vwap`（防止 `pv1` 污染）。

### S6 — Merton 结构信用（零 model216 / 零 model250）
```text
group_rank(MERTON_DISTANCE_TO_DEFAULT, industry)
```

---

## 二、跨区域 / 双库融合 / 稳健性攻坚骨架（知识库高赞实证）

### S7 — 跨源 Rank 乘积去相关（双库 RA 逃生首选，Post 44462356063895）
```text
group_neutralize(rank(A) * rank(B), densify(industry))
```
- 用途：纯 ATOM 连续 2 批卡 `LOW_2Y_SHARPE` 触发逃生阀时，引入第 2 互补非 `pv1` 数据集在 rank 空间正交融合，解锁 7Y/10Y `IS_LADDER_SHARPE` 并同步降 SC/PC。

### S8 — 双重分组标准化救 Robust 比例（ASI MINVOL1M 实证，Post 42692435210903）
```text
winsorize(
  group_zscore(
    ts_sum(ts_rank(group_zscore(ts_backfill(F, 252), country), 20, constant=1), 20),
    country
  ),
  std=2.7
)
```
- 机理：时序前先做内部 `group_zscore` 剥离国家/行业横截面偏移，时序后再做外层归一化；实测将 Robust/IS 比例从 `0.849(FAIL)` 抬至 `0.905~0.927(PASS)`（单国市场将 `country` 退化为 `sector`/`industry`）。

### S9 — 稀疏事件「慢净买 + 快脉冲」双腿（AMR/INSIDERS 实证，Post 43217947413143）
```text
slow_net = ts_mean(ts_backfill(BUY, 20), 66) - ts_mean(ts_backfill(SELL, 20), 66);
fast_buy = ts_mean(ts_backfill(BUY, 20), 40);
normalize(add(rank(slow_net), rank(fast_buy)), useStd=true, limit=0.75)
# settings.neutralization = STATISTICAL, decay = 0, truncation = 0.08
```
- 机理：专治事件型稀疏字段的 `CONCENTRATED_WEIGHT`（实测从 50.8% FAIL 修至 PASS，10 年 Sharpe 全正）。

### S10 — 脉冲保峰 + 组内相对化 + 重尾凸性（ASI/KOR 迁移实证，Post 43195847866007）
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

### S11 — 金字塔点亮轻量外挂（EARNING / RISK，Post 36567313820567）
```text
# 点亮 EARNING 塔（财报前清仓避跳空）
trade_when(1, ATOM_SIGNAL, ern3_next_interval < 5)

# 点亮 RISK 塔（对多因子风险库正交）
vector_neut(ATOM_SIGNAL, RISK70_FIELD)
```
- 适用于已有强 ATOM 信号且需要点亮空白金字塔，或 PC 卡在 `0.70–0.72` 临界点时；注意会解除单库 ATOM 身份。

### S12 — SuperAlpha JPN 553 组合模板（Post 43899890201111）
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
- `prod_correlation` 区间（band）每提交 1 条 SA 需重扫错开被污染区间。

## 使用纪律
- 落地前必过 `wqb precheck`；非 PPA 槽强制满足 `ops > 8 或 fields > 3`（除非 `--allow-ppa-dual` 或 `delay == 0`）。
- 探索批强制 `5 模板 + ≥3 裸信号原创`，严禁 8 式全部套用上述模板换参。
