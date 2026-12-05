# Fitness 提升专项字典（wqb-repair 弹药库）

> 证据来源：知识库实测帖 forum_43583631005719 / forum_42861691329431 与仓内 `dead-paths.md`（`FB-DEAD-02`）。

## 核心公式与病灶拆解
- `fitness = sharpe × sqrt(ret / max(tvr, 0.125))`
- **换手率（tvr）治理优先于 Sharpe 冲刺**：高换手（如 46%）会直接腰斩 Fitness 并打穿 Margin；当 `tvr` 接近 12.5% 分母拐点时收益效率最高。

## 有效提 Fitness 杠杆（单变量手术）
1. **补数据连续性**：用 `ts_backfill` 填补缺失断点，稳定截面覆盖与持仓连续性（避免 5~6 层 `group_backfill` 慢查询）。
2. **源头平滑 + `hump` 限速器**：在信号源做 `ts_mean`/`ts_decay_linear`；窗口冻结时用 `hump` 过滤微小变动。
3. **时序转折与乘法交互**：用 `ts_arg_min`/`ts_arg_max` 刻画极值时序，或用非对称乘法 `MAIN * (1 - k * rank(crowding))` 替代简单线性相减。
4. **控制算子复杂度**：精炼结构，避免堆叠算子造成 IS 虚高、OS 塌陷。

## 严禁死路
- **盲目拉高 `settings.decay`（`FB-DEAD-02`）**：EMEA 2 修/75 坏、APAC 2 修/97 坏；decay 12/16/20 常逐位饱和。
- **单式叠武器**（`quantile` + `winsorize` 叠加）：被栈武器守卫拦截。
