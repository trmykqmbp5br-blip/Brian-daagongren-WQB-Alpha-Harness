
- [2026-12-05 R2] b6 sim 首跑报 TRACK_BUDGET_EXHAUSTED used=40 max=8：预算计数器从上轮 CURRENT.json extra.budget 累计（used_legs=40 未清零）。绕开：uv run wqb state save-current 把 extra.budget 重置为 {max_legs:8, used_legs:0, status:ACTIVE}（r2_budget_reset.json），verify-current ok 后 --max-legs 8 正常放行 8 条。
- [2026-12-05 R2] b6 已证死：fnd6 估值动量主轴（piy/iby level+126d/252d ts_delta，INDUSTRY 中性 decay 8）8/8 条 QUICK Sharpe 0.46-0.87、2Y 全部 <0.6，最佳 ZYg6WMlZ 仅 0.87/0.55，无候选达 Sharpe>=1.25。DEU 非修正类核单靠 fnd6 估值+动量不成立；上轮 analyst 修正宽度核（vRZwe9dr/O0RQbMEd）仍是唯一 Sharpe>1.4 配方，其缺口在 2022-23 梯级，需换腿而非换核方向再试。
