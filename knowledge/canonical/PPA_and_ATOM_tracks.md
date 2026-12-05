# PPA 与 ATOM 通道定版规则（canonical, ≤4KB）

> 来源：知识库 Post 45243923553815 / 44770798147735 / 44870101731351 / 44848770252055 / 39975714633751 / 45027857179415。

## 1. 三个独立字段（严禁混淆）
- `themes`（`MATCHES_THEMES`）：平台自动判定，仅代表几何匹配主题，**不等于 PPA 资格**。
- `classifications`（`POWER_POOL:POWER_POOL_ELIGIBLE` / `DATA_USAGE:SINGLE_DATA_SET`）：平台自动判定；**唯一真值来源**。
- `tags: ["PowerPoolSelected"]`：手动参赛开关。删 Tag = 退出主题榜与 CPPAP，但**不释放 Power Pool 自相关池席位**，新 PPA 仍与其算 PPAC（<0.5）。

## 2. PPA 隐式分流与配额陷阱
- **结构硬线**：唯一算子 ≤8（剔除 `ts_backfill` / `group_backfill`）且非豁免字段 ≤3（剔除 `country/exchange/market/sector/industry/subindustry` 6 个分组字段）；四大主区必须配风险中性化；Description 必须 ≥100 字符（三段式 `Idea:` + `Rationale for data/operators used:`）。
- **Lesson 61 防呆**：Delay-1 股票 Alpha 只要满足 `ops ≤ 8 且 fields ≤ 3`，平台会强制按 PPA 路由，触发 403。非 PPA 槽位必须满足 `ops > 8 或 fields > 3`（刻意冲 `PPA+ATOM` 双标除外）。
- **提交顺序陷阱（平台 Bug）**：单区自然月纯 PPA 上限 10 个，**一旦先交满 10 个纯 PPA，当月该区所有新 PPA（含免限额的 `ATOM+PPA`）全被锁死**。铁律：**先交 `ATOM+PPA`，纯 PPA 放最后**。

## 3. CPPAP（Margin 保卫战）
- PPA 费后实盘权重极高，高换手（30–45%）薄 Margin（5–7bp）会拖垮 CPPAP。
- 区域 Tag 地板：USA ≥5–8bp、EUR ≥8–10bp、GLB/ASI ≥12–15bp；小区域尽量不挂 `PowerPoolSelected`。
  硬门槛读 `regions.<R>.margin_min_bps`，PPA 标签地板 = `max(5, 区域地板×0.5)`
  （`core/gates.py:_region_margin_floors`）；薄 Margin 只打 `SUBMIT_WITHOUT_PPA_TAG_RECOMMENDED`，不判死。
- 战术：命中高换手主题但 Margin 偏薄的 `ATOM+PPA`，可走 Regular 额度提交但**暂不挂 `PowerPoolSelected` Tag**，等观察 OS 后再决定是否挂标。

## 4. ATOM 纯血统与阶梯逃生阀
- **红利**：单数据集免 `IS_LADDER_SHARPE`，只看 `LOW_2Y_SHARPE`（非 CHN 1.59 / CHN 2.08，换手 <30% 享 ×0.85 折扣）；不占纯 PPA 限额；拉升 30 日 `S_A` 与 Genius `Avg distinct Fields/Alpha`。
- **免费判别**：回测后扫 `is.checks`——出现 `LOW_2Y_SHARPE` 且无 `IS_LADDER_SHARPE` 即单库窄门；本地门禁严禁写 `ladder_value or 0 < limit`，否则 `None` 变 `0` 杀光全部 ATOM。
- **防 `pv1` 污染**：严禁在非 `pv1` ATOM 中混入 `cap/close/returns/vwap` 或调用 `convert()/inst_pnl()`，否则丢 ATOM 标签且金字塔倍率按最低数据集（1.0x）结算。
- **阶梯逃生阀**：单数据集纯 ATOM 连续 **2 批**卡死 `LOW_2Y_SHARPE`（全期 Sharpe 尚可），第 3 批确定性切入第 2 互补非 `pv1` 数据集转双库 RA，解锁 7Y/10Y Ladder。
