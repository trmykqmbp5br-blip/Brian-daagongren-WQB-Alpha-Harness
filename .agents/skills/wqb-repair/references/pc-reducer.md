# ProdCorr 降相关专项字典（wqb-repair 弹药库）

> 证据来源：知识库实测帖 forum_39648229750167 / forum_41359223862039 / forum_41939553020567 / forum_42082175035159 / forum_31431137051927 与仓内 `knowledge/canonical/DEU_model.md`。

## 按当前 ProdCorr 区间分流动作

| 当前 PC 区间 | 推荐优先动作 | 实测成功率 / 代价 |
| :--- | :--- | :--- |
| `0.70 – 0.75` | 改数学运算（减→除、`ts_delta(x, d)`→`ts_delta(x, d) / abs(ts_delay(x, d))`）或调整时间尺度（如 `ts_min_diff` 126→63） | 17%–26%，Sharpe 仅损 `-0.05 ~ -0.12` |
| `0.75 – 0.85` | 换同族/跨库字段（39%，`-0.08`）+ 稀疏门控 `trade_when(cond, MAIN, nan)` 或 `group_zscore` 重塑分布（30%，`-0.11`）；高余量（Sharpe >1.75）可用组合策略 | 组合策略 61%，Sharpe 损 `-0.18` |
| `> 0.85` | 直接换市场（USA→EUR/ASI，53%，`-0.22`）或切至 virgin 数据集（`alphaCount≈0`）；同库 3 轮仍 >0.75 立即关分支 | 调算子无法救拥挤底层信号 |

## 本地省 PC 额度技巧
- 先跑本地 SelfCorr `< 0.5` 预筛，再用已测 PC 曲线按三角不等式 `xy - sqrt((1-x^2)(1-y^2))` 估 ProdCorr 下限，下限 >0.7 直接跳过平台 PC。

## 严禁死路
- **窗口 ±10% 雕花**（`PC-DEAD-01`）：伪变异，PC 降幅 <0.05 且被 MD5 拦截。
- **盲目加重中性化**（如 `NONE`→`STATISTICAL`）：22% 成功率且实测 IS→OS 衰减从 `-16.4%` 恶化至 `-57.9%`。
- **为压 PC 抽干 Margin**：过度截断会打穿 Margin 地板，必须联动检查逐年 Margin。
