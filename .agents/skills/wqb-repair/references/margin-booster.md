# Margin 提升专项字典（wqb-repair 弹药库）

> 证据来源：知识库实测帖 forum_42950673880343 / forum_41318082888343 / forum_42517534433303 / forum_43583631005719。

## 硬地板与诊断原则
- **逐年看近 2–3 年 Margin，严禁拿 10 年均值遮盖近期塌陷**（Margin 衰减通常早于相关性恶化）。
- 参考分地区底线：常规线见 `AGENTS.md` §4.2（USA ≥8bp、EUR ≥10bp、GBR/DEU/ASI/GLB ≥15bp、
  IND/MEA ≥20bp）；PPA 持仓清理参考底线：USA 5bp、EUR 8bp、GLB/ASI 12bp。
  **数值以 `config/settings.yaml -> regions.<R>.margin_min_bps` 为准**，本节只是读法。

## 有效提 Margin 杠杆（按性价比排序）
1. **换手压至 12–13% 甜点区**：换手 >20% 先降换手；降至 ~12.5% 附近 Fitness 几乎无损而 Margin 近线性改善，且 `turnover < 30%` 触发官方 IS-Ladder 阈值 ×0.85 补偿。
2. **用线性衰减窗替代等权平均**：优先在信号源用 `ts_decay_linear` 替代等权平均（严禁盲目拉高 `settings.decay`，防打坏 2Y/Fitness）（实测可将 7bp 修至 12.5bp）。
3. **拉长信号持有语义**：把日频变化改成周/月频反应（`ts_delta` / `ts_rank` 大窗口），降低摩擦磨损。

## 严禁死路
- **极度平滑榨干活跃度**：单笔 Margin >20bp 但 Sharpe 塌到 0.2 属于废因子。
- **单调重塑器（sigmoid 族）硬降换手**：其信号本体即高频变化，降换手等于杀信号，直接换方向。
- **连续两轮 Margin 仍破地板**：归档为方向问题，换字段或结构，禁止雕参数。
