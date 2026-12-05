# 证死清单（带证据死路字典，供 wqb-repair / wqb-generator 查阅）

> 纪律：命中下列死路直接 REJECT，不得重复烧回测/PC 额度。
> 追加门槛：必须附 `batch_id / 日期 / 区域 / fail_label / fail_basis`；**严禁将 `TECH_FAIL`（超时/429/语法错）写入方向死路**（Post 45026356255767）。

## 一、结构与平台机制死路（跨区域通用）

| 编号 | 死路手法 | 证死事实与机制归因 | 替代方案 | 来源 |
| :--- | :--- | :--- | :--- | :--- |
| `DP-SYS-01` | 嵌套 5~6 层 `group_backfill(..., industry, 63)` | 单批 20~30 分钟极易超时 | 改用 `ts_backfill(x, 63)` 或 ≤2 层 `group_backfill` | `DEU_model.md` |
| `DP-SYS-02` | 单式叠满多把分布武器（`quantile` + `winsorize`） | 被栈武器守卫拦截，过拟合且损耗信号 | 二选一 | `DEU_model.md` |
| `DP-SYS-03` | 纯 ATOM 表达式混用 `cap/close/returns/vwap` 或 `convert()`/`inst_pnl()` | 隐式引入 `pv1`，瞬间丢失 `SINGLE_DATA_SET` 标签且触发金字塔倍率木桶效应跌至 `1.0x` | 仅用 6 个豁免分组字段或本数据集自带辅助字段 | Post 44770798147735 |
| `DP-SYS-04` | 对 flag/code 类向量字段用 `vec_count` 当“当日事件数” | 元素个数按构造恒定，整条腿塌成常数，20 条全批 Sharpe `-0.43~+0.30` 且不同字段小数点后 4 位雷同 | 先验原始腿横截面变异，不同字段指标完全雷同立刻停测 | Post 44848770252055 |
| `DP-SYS-05` | 对低覆盖字段套 `rank/quantile/scale/truncation` 试图修 `CONCENTRATED_WEIGHT=1.0` | 该日全宇宙仅 1 只票有数据，归一化无法无中生有，数值永远卡 1.0 | 查报告日覆盖率，换 `coverage≈1.0` 字段或先 `ts_backfill` | Post 44848770252055 |
| `DP-SYS-06` | 删 `PowerPoolSelected` Tag 企图腾出 PPAC（`<0.5`）相关性空间 | 官方机制确认：删 Tag 仅退出主题榜/CPPAP，该 Alpha 永久留在 PP 自相关池 | 提交前严控同家族数量（≤1~2 只），降 PPAC 只能改表达式 | Post 43411920922519 / 45243923553815 |
| `DP-SYS-07` | 同月同区先交满 10 个纯 PPA 再交 `ATOM+PPA` | 平台 Bug：满 10 个纯 PPA 后锁死当月该区所有新 PPA（含免配额双标） | 强制调整提交顺序：先交 `ATOM+PPA`，纯 PPA 留到后面 | Post 39975714633751 / 45243923553815 |
| `DP-SYS-08` | SuperAlpha 用 `combo_a(rank(alpha), ...)` 或 `combo="1"` 等权 | `rank(alpha)` 导致 Sharpe 归零；等权 `combo="1"` 使 PC 飙升至 0.46+；`combo_b/c` 不存在 | 用 `combo_a(normalize(alpha), nlength=126, mode='algo1')` | Post 43899890201111 |
| `DP-SYS-09` | 对季频/慢频字段套 `ts_delta(x, 5)` 或 `ts_rank(x, 5)` | 5 日窗口内数值几乎不变，产生空转噪声 | 先测 `ts_std_dev(F, N) != 0 ? 1 : 0` 确认更新频率再配窗口 | Post 45503261822359 |

## 二、参数微调与降相关死路

- **`FB-DEAD-02` 盲目拉高 `settings.decay` 救 `LOW_FITNESS`**：EMEA 2 修/75 坏、APAC 2 修/97 坏；ASI 下 `decay=60` 会直接打崩 Robust Sharpe 与 Robust Returns 比例（Post 42692435210903）。
- **`PC-DEAD-01` 窗口 ±10% 雕花**：伪变异，ProdCorr 降幅 <0.05 且被 MD5/微调闸门拦截（Post 39648229750167）。
- **`PC-DEAD-02` 盲目加重中性化（`NONE`→`STATISTICAL`）降 PC**：仅 22% 成功率且 USA D1 实测 IS→OS 衰减从 `-16.4%` 恶化至 `-57.9%`（Post 42082175035159）。
- **`PC-DEAD-03` 同区域换宇宙企图降 ProdCorr**：生产池相关不认宇宙边界，单腿骨架换 3 个宇宙 PC 仍死锁 `0.80–0.92`（Post 44848770252055）。
- **`PC-DEAD-04` 同数据集连续 3 轮调参 PC 仍 >0.75**：底层信号拥挤（如 `risk72` / `model38` / `-returns` 主导），立即切 virgin 数据集或换市场（Post 41359223862039）。

## 三、区域与数据集已证死清单

| 区域 / 宇宙 | 证死对象 | 证死事实 | 来源 |
| :--- | :--- | :--- | :--- |
| `DEU/TOP500` | `model264` / `model53` / `model106` | 最高 Sharpe 0.60 / 0.32；`model106` 未回填换手 80% | `DEU_model.md` |
| `DEU/TOP500` | `model216_armrecommendationscore` | 高 ProdCorr `0.7221` | `DEU_model.md` |
| `DEU/D0` | 混用 D1 字段 | 空结果 | `DEU_model.md` |
| `EUR/TOP800` | 旧批 6 个已测数据集 | 最高 Sharpe 仅 1.03，暂不投入 | `DEU_model.md` |
| `USA/TOP3000` | `option8` / `option9` 套传统 1-2-3 阶模板 | 7,728+1,755 回测零 RA 达标，短线博弈 Margin 极薄 | Post 33953772547607 |
| `ASI/MINVOL1M` | `ts_rank(..., 120)` 替代 `rank(20)` | 所有已测结构中 `rank(120)` 均杀死 2Y Sharpe | Post 42692435210903 |
| `AMR/TOP600` | 稀疏内部人数据用 `SUBINDUSTRY/INDUSTRY/SECTOR` | 多次失败且救不了集中度，须改 `STATISTICAL` | Post 43217947413143 |

## 四、工程坑备忘（防脚踝伤）
- 代码严禁写 `(ladder_value or 0) < limit`：纯 ATOM 无 `IS_LADDER_SHARPE` 检查项（为 `None`），压成 `0` 会静默杀光整批 ATOM（Post 44848770252055）。
- `WQBAdapter(config=cfg, storage=storage)` 必须关键字传参；`SimResult` 利润率属性为 `margin_bps`；`evaluate_ra_checks` 返回 3 元组。
- batch_id=glb_ppa_2026W49/b4 | fail_label=LOW_GLB_AMER_SHARPE | fail_basis=GLB/TOPDIV3000 FULL 5-legs: best Sh 0.31 with AMER 0.17/EMEA 0.36/APAC 0.47; absolute-EPS and targetprice-spread constructions die on the region trio before LOW_SHARPE. GLB D1 has no D0 fallback. | sample_n=13
- batch_id=eur_ra_2026W49/b4 | fail_label=LOW_SHARPE | fail_basis=EUR/TOP800 QUICK 8-legs best Sh 0.37 (akerEOb9) / Mgn 14.4bp; simple cross-sectional blends of fnd23 ratios and model26 ARM changes stay below LOW_SHARPE 1.25. Two prior runs were lost to a field typo (mdl26_arm_score_change_30 does not exist) that precheck could not catch offline. | sample_n=8
- batch_id=glb_ppa_2026W49/b8-b10 | fail_label=PROD_CORRELATION | fail_basis=GLB/techindi_model 分布宽度族(S11): 9 条三区全过的构造(Sharpe 2.27-4.30)实测 PC 全部 0.809-0.992, 硬门槛 0.70. 已试 4 类降 PC 杠杆——横截面 group_rank(0.8092)、多腿合成(0.8192)、门控 trade_when(0.8533)、纯水平量(0.8442)——PC 几乎不变, 证明是该数据集在生产池中的拥挤特性而非构造问题. 同源单点预测与分布宽度同族. | sample_n=9
- batch_id=glb_ppa_2026W49/b12 | fail_label=LOW_SHARPE | fail_basis=GLB/MINVOL1M signed_power 降 PC 杠杆在 techindi 分布宽度族上失效: 套 signed_power(zscore(CORE),3) 后 Sharpe 从 3.38 跌到 -0.15 (AMER -0.45/EMEA -0.17/APAC 0.22), 与论坛帖末尾警告一致(该杠杆非万能, PC 与 Sharpe 同向互斥的族应判死). 同批 tanh 版本保住 Sharpe 1.56 但三区仍差 APAC 0.71. MARKET 中性化比 SUBINDUSTRY 整体更差. | sample_n=5
- batch_id=glb_ppa_2026W49/b13 | fail_label=PROD_CORRELATION | fail_basis=GLB 多源堆叠降 PC 假设被证伪: 把 analyst69 腿加入 techindi 核心(3字段 PPA 合规)后, PC 反而从 0.8145 升到 0.9214/0.9292, 且 Sharpe 从 3.38 稀释到 1.23-1.63. 同一批里 group_neutralize 变体 PC 0.8435 仍超 0.70. 结论: DEU 上 PC=0.539 的 w月insorize+多层add 结构不可跨区搬——GLB 池对 techindi 分布宽度族已饱和. | sample_n=5
- batch_id=glb_ppa_2026W49/b14 | fail_label=LOW_SHARPE | fail_basis=GLB virgin MATRIX 字段 stock_cluster_dl.principal_component_features_12 (cov 1.000, 仅17用户) 三种构造全灭: drift -0.08, group_rank -0.18, level -0.53; 三区亦无一条过. 该字段无方向性预测力, 低拥挤但无信号. 结合本轮实勘: GLB 上低拥挤(userCount<300)数据集几乎全是 VECTOR 或 cov<0.5 (insider 0.49/fnd7 0.37/earnings6 0.33), 低拥挤与高覆盖MATRIX互斥. | sample_n=3
- batch_id=glb_ppa_2026W49/usa1-2 | fail_label=LOW_SHARPE | fail_basis=S11 (techindi 分位数分布宽度 ts_av_diff/ts_min_max_diff) 迁至 USA 全线失效: TOP3000 Sharpe 0.18-0.84 (PC 0.536-0.574), TOP500 0.18-0.37 (PC 0.485-0.554). PC 均远低于 0.70 门槛, 证明不是拥挤而是信号不成立——该结构是 GLB 特有现象(跨境不确定性扩散), 不能跨区搬. 字段桥接正确: GLB techindi19_1 → USA _11 语义一致(cov 0.9996/1.0). 已试 TOP500/TOP3000 × 126/63/252 窗口 × SUBINDUSTRY/INDUSTRY/group_zscore/trade_when 全部无效. | sample_n=10
- batch_id=glb_ppa_2026W49/b15-16 | fail_label=LOW_2Y_SHARPE | fail_basis=GLB/MINVOL1M 最优候选 d5Y5wlWJ: Sharpe 2.70 PASS, Fitness 1.39 PASS, 三区 AMER 1.27/EMEA 1.08/APAC 2.44 全 PASS, PC 0.4375 远低于 0.70; 唯一缺口 LOW_2Y_SHARPE=1.54 差门槛 1.58 仅 0.04. 关键配方: trade_when 紧门控(ts_rank(ts_std_dev(spread,120),252)>0.7) + FAST 中性化 + decay=20 + truncation=0.04. 对比: 同式 STATISTICAL/decay100 只有 Sh1.63 且 EMEA 0.91/APAC 0.96 双 WARNING, 降到 decay=40 后 Sh2.18/APAC 1.68, 再换 FAST+decay20 后三区全过且 Fitness 1.39. 证据: 紧门控是低 PC 的来源(PC 0.33-0.44), FAST+低decay 是 EMEA 的解. | sample_n=4
- batch_id=glb_ppa_2026W49/b17-18 | fail_label=NONE_GATE_OPEN | fail_basis=GLB 全链路放行候选 XgVgPpw0: screen PASS + end-gate PASS + prodcorr PASS(PC 0.5771) + pc-preflight PROCEED_PC. 指标 Sharpe 2.41 / Fitness 1.32 / 2Y 2.74 / AMER 1.38 / EMEA 1.38 / APAC 1.85, 零 FAIL. 配方: trade_when(ts_rank(ts_std_dev(spread,120),252)>0.7, ts_av_diff(ts_min_max_diff(spread,252),252), -1), settings GLB/MINVOL1M D1 COUNTRY decay=60 trunc=0.05. 演进链: STATISTICAL/d100 -> Sh1.63 双warning; decay40/FAST -> Sh2.70 但 2Y 1.54 差0.04; COUNTRY/d60 -> 2Y 2.74 且 EMEA 1.38, 全面达标. 关键: 抬 2Y 用 COUNTRY 中性化+decay60, 不是加窗口. | sample_n=4
- batch_id=deu_2026W49/b1-b5 | fail_label=DEU_analyst7_revision_breadth_family_dead | fail_basis=2023 单年全负（-0.56~-0.88）→ LOW_2Y_SHARPE 必挂；最优 npmxzkMd Sh1.71/2Y 0.06、zqgKjv0E Sh1.69/2Y 0.5，无候选过 IS 硬线 | sample_n=40
- batch_id=eur_ra_2026W49/b2,b3,b4,b6 | fail_label=EUR_scatter_dead_families | fail_basis=27 legs 全 LOW_SHARPE<0.7；b6 证明 COUNTRY 中性化 settings 变体全 <0.62，country 优势来自表达式内 group_rank(country) 轴 | sample_n=27
- batch_id=theme_2026W49/b1,b2 | fail_label=EUR_D1_slow_quality_theme_family_dead | fail_basis=13 legs 上限 Sharpe 0.42（门槛 1.58），触发证伪规则 best<0.80；与 dead-paths 已载 EUR/TOP800 旧数据集上限 Sh1.03 结构性印证 | sample_n=13
