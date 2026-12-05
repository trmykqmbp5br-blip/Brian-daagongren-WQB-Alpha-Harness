# 平台机制死路（跨区域通用，来源为社区实测帖）

> 本文件只保留**平台机制层面**的死路（官方/社区帖子已证实），供 `wqb-repair` / `wqb-generator` 避坑。
> 历史战役跑出的具体结论已全部清除——那些结论来自当时的过严约束，会误导新一批探索。
> 追加门槛：必须附 `batch_id / fail_label / fail_basis / sample_n`，由 `wqb state kb-append` 自动校验；
> **严禁将 `TECH_FAIL`（超时/429/语法错）写入方向死路**。

## 一、结构与平台机制死路

| 编号 | 死路手法 | 机制归因 | 替代方案 | 来源 |
| :--- | :--- | :--- | :--- | :--- |
| `DP-SYS-01` | 嵌套 5~6 层 `group_backfill(..., industry, 63)` | 单批 20~30 分钟极易超时 | 改用 `ts_backfill(x, 63)` 或 ≤2 层 | Post 45026356255767 |
| `DP-SYS-02` | 单式叠满多把分布武器（`quantile` + `winsorize`） | 被栈武器守卫拦截，过拟合且损耗信号 | 二选一 | Post 45027857179415 |
| `DP-SYS-03` | 纯 ATOM 表达式混用 `cap/close/returns/vwap` 或 `convert()`/`inst_pnl()` | 隐式引入 `pv1`，丢失 `SINGLE_DATA_SET` 标签并触发金字塔倍率木桶效应 | 仅用 6 个豁免分组字段或本数据集自带辅助字段 | Post 44770798147735 |
| `DP-SYS-04` | 对 flag/code 类向量字段用 `vec_count` 当「当日事件数」 | 元素个数按构造恒定，整条腿塌成常数 | 先验原始腿横截面变异，不同字段指标雷同立刻停测 | Post 44848770252055 |
| `DP-SYS-05` | 对低覆盖字段套 `rank/quantile/scale/truncation` 修 `CONCENTRATED_WEIGHT=1.0` | 该日全宇宙仅 1 只票有数据，归一化无法无中生有 | 查报告日覆盖率，换 `coverage≈1.0` 字段或先 `ts_backfill` | Post 44848770252055 |
| `DP-SYS-06` | 删 `PowerPoolSelected` Tag 企图腾出 PPAC 空间 | 删 Tag 只退出主题榜，该 Alpha 永久留在 PP 自相关池 | 提交前严控同家族数量；降 PPAC 只能改表达式 | Post 43411920922519 |
| `DP-SYS-07` | 同月同区先交满 10 个纯 PPA 再交 `ATOM+PPA` | 平台 Bug：满 10 个纯 PPA 后锁死当月该区所有新 PPA | 先交 `ATOM+PPA`，纯 PPA 留到后面 | Post 39975714633751 |
| `DP-SYS-08` | SuperAlpha 用 `combo_a(rank(alpha), ...)` 或 `combo="1"` 等权 | `rank(alpha)` 致 Sharpe 归零；等权使 PC 飙升 | `combo_a(normalize(alpha), nlength=126, mode='algo1')` | Post 43899890201111 |
| `DP-SYS-09` | 对季频/慢频字段套 `ts_delta(x, 5)` / `ts_rank(x, 5)` | 5 日窗口内数值几乎不变，产生空转噪声 | 先测 `ts_std_dev(F, N) != 0` 确认更新频率再配窗口 | Post 45503261822359 |

## 二、参数微调与降相关死路

- **`FB-DEAD-02` 盲目拉高 `settings.decay` 救 `LOW_FITNESS`**：受区域所限成功率极低；ASI 下 `decay=60` 直接打崩 Robust Sharpe 与 Robust Returns 比例（Post 42692435210903）。
- **`PC-DEAD-01` 窗口 ±10% 雕花**：伪变异，ProdCorr 降幅 <0.05 且被 MD5/微调闸门拦截（Post 39648229750167）。
- **`PC-DEAD-02` 盲目加重中性化（`NONE`→`STATISTICAL`）降 PC**：成功率约 22%，且 USA D1 实测 IS→OS 衰减显著恶化（Post 42082175035159）。
- **`PC-DEAD-03` 同区域换宇宙企图降 ProdCorr**：生产池相关不认宇宙边界，单腿骨架换宇宙 PC 仍死锁（Post 44848770252055）。
- **`PC-DEAD-04` 同数据集连续多轮调参 PC 仍高位**：底层信号拥挤，立即切 virgin 数据集或换市场（Post 41359223862039）。

## 三、区域结构性红线（社区实测，非某次战役结论）

| 区域 / 宇宙 | 高危手法 | 机制归因 | 来源 |
| :--- | :--- | :--- | :--- |
| `USA/TOP3000` | `option8` / `option9` 套传统 1-2-3 阶模板 | 短线博弈 Margin 极薄（Post 33953772547607） | Post 33953772547607 |
| `ASI/MINVOL1M` | `ts_rank(..., 120)` 替代短窗口 | 长窗口杀死 2Y Sharpe | Post 42692435210903 |
| `AMR/TOP600` | 稀疏内部人数据用 `SUBINDUSTRY/INDUSTRY/SECTOR` | 分组中性化救不了集中度，须改 `STATISTICAL` | Post 43217947413143 |

## 四、工程契约（代码层硬约束）

- 禁止 `(ladder_value or 0) < limit`：纯 ATOM 无 `IS_LADDER_SHARPE`，压成 `0` 会静默杀光整批。
- `WQBAdapter(config=cfg, storage=storage)` 必须关键字传参；`SimResult` 利润率属性为 `margin_bps`。
- `evaluate_ra_checks(res.checks or [])` 返回 3 元组 `(fail_cnt, failed_checks, diag_warns)`。
- batch_id=eur_ra_2026W49/b7 | fail_label=EUR_anl69_rankspread_repair_exhausted | fail_basis=8 腿单轴修复族 best Sh 1.02（符号翻转 9q8Ya9lo，2Y -0.55 恶化）/1.01（QPOM2nOg ts_decay_linear15，mgn 89→102bps 唯一有效抬升轴）；quantile-cauchy→gaussian 即崩 1.04→0.68；hump/winsorize/group_rank(country) 全 ≤0.6；全族 2Y 0.03-0.20 结构性近端衰减 | sample_n=8
- batch_id=deu_2026W49/b6 | fail_label=DEU_fnd6_valuation_momentum_axis_dead | fail_basis=fnd6 估值动量主轴 8/8 QUICK Sh 0.46-0.87（最佳 ZYg6WMlZ 0.87/2Y 0.55/mgn 26.5bps），piy/iby level+126d/252d ts_delta 全形态（add/group_rank/quantile/signed_power/revty 卫星）不成立 | sample_n=8
- batch_id=theme_2026W49/b3a | fail_label=EUR_TOP2500_pv_probe_platform_stall | fail_basis=2 腿提交、0 腿返回：EUR/TOP2500 QUICK 模拟 3600s 轮询超时复现 2 次（4 个 sim id 残留，DELETE 清理 404/400），平台级故障非信号证死；证伪规则 best<0.80 无法执行判 UNKNOWN | sample_n=2
