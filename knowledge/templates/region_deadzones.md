# 区域死区地图（仅录自家已证死组合）

> 初始种子取自 `knowledge/canonical/DEU_model.md` 与 `.agents/skills/wqb-repair/references/dead-paths.md`。
> 纪律：仅在真实回测证死后追加（必填：区域 / 宇宙 / 数据集或手法 / 证死数据 / 来源），禁止无证据猜想。

| 区域 | 宇宙 | 已证死数据集 / 手法 | 证死数据与归因 | 来源 |
| :--- | :--- | :--- | :--- | :--- |
| DEU | TOP500 | `model264` | 最高 Sharpe 仅 0.60 | `DEU_model.md` |
| DEU | TOP500 | `model53` | 最高 Sharpe 仅 0.32 | `DEU_model.md` |
| DEU | TOP500 | `model106` | 未回填，换手高达 80% | `DEU_model.md` |
| DEU | TOP500 | `model216_armrecommendationscore` | 高 ProdCorr `0.7221` | `DEU_model.md` |
| DEU | TOP500 | `DEU D0` 混用 D1 字段 | 空结果 | `DEU_model.md` |
| EUR | TOP800 | 6 个已测数据集（旧批） | 最高 Sharpe 仅 1.03，暂不投入 | `dead-paths.md` |
| EMEA / APAC | 通用 | 盲拉 `decay` 救 `LOW_FITNESS` | EMEA 2 修/75 坏、APAC 2 修/97 坏（`FB-DEAD-02`） | `dead-paths.md` |
