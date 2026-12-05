# ASI 与 GLB 区域定版作战手册（canonical, ≤4KB）

> 来源：知识库 Post 42692435210903 / 43195847866007 / 34228252820503 / 43411920922519 / 38720223996439 / 44506972640535。

## 1. 为什么优先配置 GLB 与 ASI
- 多轮 OS 实测复盘显示：USA / EUR 在部分月份 OS/IS Ratio 波动剧烈，而 **GLB（全球天然分散）与 ASI（独立资金行为）的 OS 留存与稳定性显著更优**，是稳住 VF 与 PPA Combine 的主力压舱石。
- 并发上限差异：非 GLB 区域支持 8 并发；**GLB 严格限 4 并发**（每批 4–5 式，超 5 式下游报错），ASI 建议 3–4 并发起跳并按 429 动态升降。

## 2. ASI（`MINVOL1M`）核心攻防
- **动态 Robust 门槛**：`LOW_ROBUST_UNIVERSE_SHARPE.WITH_RATIO` 要求 `Robust Sharpe ≥ 0.9 × IS Sharpe`，且需过 `Japan Robustness Sharpe > 1.0`。盲目堆高 IS Sharpe 会同步抬高门槛。
- **破局结构（双重分组标准化）**：
  - 单做结尾 `group_zscore(..., country)` 会吃掉原宇宙横截面特性，Robust 比例卡在 `0.80–0.89`；
  - 改纯个股时序归一化虽能把比例推到 `0.98+`，但会杀死横截面收益（IS 崩）；
  - **正解**：时序前先做内部 `group_zscore(ts_backfill(F, 252), country)`，走完时序后再套外层 `group_zscore(..., country)` + `winsorize(..., std=2.0~2.7)`，可兼顾 IS 与 `>0.90` Robust 比例。
- **参数铁律**：时序窗口限定 `{5, 20, 60, 120, 252}`；`ts_rank(..., 20)` 显著优于 `60/120`（`120` 杀 2Y Sharpe）；`ts_rank` 设 `constant=1` 可提 Margin 10–20%，但须守住 `Returns/Drawdown ≥ 0.8`；严禁用 `decay=60`（打崩 Robust 比例）。
- **跨区迁移**：ASI 上 `group_cartesian_product(country, sector)` 迁移至单国市场（如 `KOR/TOP600`）时，直接退化为 `sector`，其余参数保持不变。

## 3. GLB（`TOP3000` / `TOPDIV3000`）核心攻防
- **分区平衡硬指标**：GLB 主题与 GAC 规则常同步考核 `AMER / APAC / EMEA` 三区 Sharpe（常规建议三区均 ≥0.9，当期 PPA 主题按实时要求如 `AMER Sharpe > 1.0`）；筛选与体检卡必须显式提取 `is.glbAmer / is.glbApac / is.glbEmea`。
- **Liquid 宇宙映射**：平台 `GLB/D1 Liquid Power Pool` 主题对应的宇宙是 `TOPDIV3000`，不是 `TOP3000`。
- **Margin 与中性化**：GLB/ASI 常规 Margin 地板 ≥15bp（PPA 挂 `PowerPoolSelected` 建议 ≥12bp）；高换手脉冲信号优先 `ts_max(..., 11)` 去抖保峰（优于 `ts_mean` 磨平信号），并配合 `REVERSION_AND_MOMENTUM` 或 `CROWDING` 剔除风格拥挤。

## 4. 逐年稳健性口径（全区通用）
- 重点审查**近 2–3 年 Regime**（末段 Sharpe ≥1.4 且无 60 天以上末端停更/厂字形）；老年份偶发回撤记 `YEAR_WARN` 供人工复核，不因十年前单年低谷误杀近端强劲的活信号（Post 42274443124119 / 45091710847511）。
- 有效年份门槛与 IC 留存见 `quality_gate.py::end_gate`（`SHORT_HISTORY_REJECT` / `IC_COLLAPSE`），阈值以 `settings.yaml -> prodcorr_funnel` 为准。
