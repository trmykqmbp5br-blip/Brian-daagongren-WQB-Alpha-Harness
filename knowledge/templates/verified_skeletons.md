# 已验证表达式骨架（DEU `model` 域）

> 来源：`DEU_Model_交接与知识沉淀_20261201.md` 三拆分之一（Step 0）。
> 用途：生成器/维修时优先套用的有效骨架；只记结构，不记逐日 PnL。新骨架构思见 `config/hypothesis_templates.yaml`。

## S1 — Core+Satellite + FAST 中性化（DEU 专属，论坛 TOP500 实证）

```
zscore(group_neutralize(winsorize(CORE, std=4), bucket(rank(cap), range='0.1,1,0.1')))
  + 0.5 * zscore(group_rank(SATELLITE, subindustry))
# settings.neutralization = FAST
```
- CORE 取估值/质量主线，SATELLITE 取独立小信号；`winsorize` 仅一次，不叠加 `quantile`。
- **常数权重警示**：上面 `0.5 * zscore(...)` 仅为原始论坛表述；`expression_gate.py` 与 `kb/rules/expression_hygiene_and_tuning.md` 禁止信号组合位使用常数权重，实装必须去掉 `0.5`，改用 `add(zscore(CORE...), zscore(group_rank(SATELLITE...)))` 或先 `rank` 再合成，否则预检会拦截。

## S2 — 稀疏门控（降 PC 杠杆一）

```
trade_when(CONDITION, MAIN_SIGNAL, nan)
```
- `CONDITION` 用低拥挤度或近期分析师活跃度；改的是持仓集合，不是权重微调。

## S3 — 外层分布重塑（降 PC 杠杆二）

```
quantile(MAIN_SIGNAL, driver='gaussian')   # 配全局 rank 或 group_rank
```
- 与 S2 二选一或按家族择一，禁止同式叠满两把武器。

## S4 — 非对称乘法去拥挤

```
MAIN_SIGNAL * (1 - k * rank(crowding))
```
- 对非拥挤股保留满仓方向性，对高拥挤股压零；优于线性相减。

## S5 — 单数据集 ATOM 纯信号（免 IS_LADDER_SHARPE）

```
rank(ts_delta(PURE_STARMINE_FIELD, 20))   # 纯 predictive_starmine，单数据集
```
- 天然 30~39bps Margin / 6~8% 换手；Sharpe/PC/2Y/Margin 耦合，不做单参数硬凑。

## S6 — Merton 结构信用（零 model216/零 model250）

```
group_rank(MERTON_DISTANCE_TO_DEFAULT, industry)   # 10 年完整历史
```

## 使用纪律

- 算子精炼、无冗余；字段跨因子不重复堆砌（Genius operatorAvg/fieldAvg 考核）。
- 任何骨架落地前先过 `expr-precheck` 七查 + `Lesson 61` 路由检查（非 PPA 槽 `ops>8` 或 `fields>3`）。
