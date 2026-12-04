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
