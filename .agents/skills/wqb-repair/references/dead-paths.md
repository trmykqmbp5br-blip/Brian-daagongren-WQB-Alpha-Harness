# 证死清单（DEU `model` 域，供 wqb-repair 查阅）

> 来源：`DEU_Model_交接与知识沉淀_20261201.md` 三拆分之一（Step 0）。
> 纪律：命中下列死路直接 REJECT，不得重复浪费回测算力；新证死按“批次+日期+区域+失败归因”门槛追加。

## 结构 / 性能死路

- **嵌套 5~6 个 `group_backfill(..., industry, 63)`**：单批 20~30 分钟且易超时。改用 `ts_backfill(x, 63)` 或最多 1~2 个 `group_backfill`，单批可稳定 ~2 分钟。
- **单式叠满多把武器**（`quantile` + `winsorize` 等）：被栈武器守卫拦截；择一使用。

## DEU 死数据集

| 数据集 | 证死事实 |
| :--- | :--- |
| `model264` | 最高 Sharpe 仅 0.60 |
| `model53` | 最高 Sharpe 仅 0.32 |
| `model106` | 未回填，80% 换手 |
| `model216_armrecommendationscore` | 高 ProdCorr 0.7221 |
| `DEU D0` 混用 D1 字段 | 空结果 |
| `EUR/TOP800`（6 数据集） | 最高 Sharpe 1.03，暂不投入 |

## 参数微调死路（来自灰度演练 KB）

- **盲目拉高 decay**：DEU 区域死区中，EMEA 2 修 / 75 坏、APAC 2 修 / 97 坏；LOW_FITNESS 不得靠盲调 decay 解决（`FB-DEAD-02`）。
- **窗口 ±10% 雕花**（`PC-DEAD-01`）：伪变异，被 MD5 微调闸门拦截，不构成有效探索。

## 工程坑备忘

- Python 必须用 `d:\Brian 打工人\.venv\Scripts\python.exe`（系统无全局 python）。
- `WQBAdapter(config=cfg, storage=storage)` 必须关键字传参；DB 路径用 `DEFAULT_DATA_DIR / "wqb_state.db"`。
- `evaluate_ra_checks(res.checks or [])` 返回 3 元组 `(fail_cnt, failed_checks, diag_warns)`。
- `SimResult` 利润率属性为 `margin_bps`（无 `margin` 属性）。
