# GLB 区域专项

## 1. 结构差异
- GLB **没有 D0**，只有 D1。
- GLB 是**唯一**支持 `COUNTRY` 中性化的区域。
- 必须**同时**满足 AMER / APAC / EMEA 三个分区 Sharpe `>= 1`
  （checks: `LOW_GLB_AMER_SHARPE` / `LOW_GLB_EMEA_SHARPE` / `LOW_GLB_APAC_SHARPE`）。

## 2. 批大小
- 1 个 GLB multi-sim 任务占 **2 个并发槽**，因此单批固定控制在 **4–5 条**，
  禁止 10 条打满（`settings.yaml -> simulation.glb_max_batch_size`，
  `regions.GLB.batch_size`）。

## 3. 其它
- 中性化白名单见 `regions.GLB.allowed_neutralizations`。
- GLB 主题（Theme）与 Pyramid 乘数叠加计算；赛道优先级见 routing_and_genius.md。
