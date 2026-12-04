# 区域死区与风控红线地图

> 用途：`wqb-research` / `wqb-generator` 首批开工前必读排雷；每条均带实测来源，禁止无证据猜想。

| 区域 | 宇宙 / 场景 | 已证死数据集或高危手法 | 实测证死数据与归因 | 来源 |
| :--- | :--- | :--- | :--- | :--- |
| DEU | TOP500 | `model264` / `model53` / `model106` | 最高 Sharpe 0.60 / 0.32；`model106` 未回填换手 80% | `DEU_model.md` |
| DEU | TOP500 | `model216_armrecommendationscore` | 高 ProdCorr `0.7221` | `DEU_model.md` |
| DEU | D0 | 混用 D1 字段 | 空结果 | `DEU_model.md` |
| EUR | TOP800 | 旧批 6 个已测数据集 | 最高 Sharpe 仅 1.03，暂不投入 | `dead-paths.md` |
| USA | TOP3000 | `option8` / `option9` 跑 1-2-3 阶模板 | 9,483 次回测 0 条达标 RA，短线博弈薄 Margin | Post 33953772547607 |
| USA | D1 常规/PPA | 盲上 `STATISTICAL` 压 PC / 无风险中性化交 PPA | `STATISTICAL` 使 IS→OS 衰减达 `-57.9%`；四大主区 PPA 强制风险中性化 | Post 42082175035159 / 35961667328535 |
| CHN | D1 Python/RA | `risk72` specific-return 反复调算子 | 十几轮调参 PC 死锁 `0.79~0.90`，须换 virgin ATOM 库 | Post 41359223862039 |
| ASI | MINVOL1M | `ts_rank(..., 120)` 或 `decay=60` | `rank(120)` 杀 2Y Sharpe；`decay=60` 打崩 Robust 比例 | Post 42692435210903 |
| AMR | TOP600 | 稀疏事件库用行业中性化 / 用 `CROWDING` | 分组中性化救不了集中度，须改 `STATISTICAL` | Post 43217947413143 / 45027857179415 |
| EMEA / APAC | 通用 | 盲拉 `decay` 救 `LOW_FITNESS` | EMEA 2 修/75 坏、APAC 2 修/97 坏（`FB-DEAD-02`） | `dead-paths.md` |
| 小区域 | PPA Combine | 在小市场堆 PPA 进 `PowerPoolSelected` | 样本薄、与主区撞车且稀释权重，拖垮 PPA Combine | Post 43899580469527 |
| 非 JPN | SA 553 | 在 IND/GBR/EUR/USA/CHN/ASI 强追双 5 且 PC<0.3 | 实测均无解，仅 `JPN/TOP1600 D1` 可稳定出 553 | Post 43899890201111 |

## 区域差异化运行红线（开工校验）
- **Margin 安全地板**：USA/EUR 常规 ≥10bp（PPA Tag ≥5–8bp / 8–10bp）；GBR/DEU/ASI/GLB ≥15bp（PPA Tag ≥12–15bp）；IND/MEA ≥20bp（Post 44462356063895 / 45243923553815）。
- **并发与设置红线**：GLB 并发上限 4 批（非 GLB 8 批）；MEA 自动 `maxTrade=ON`；USA/EUR/GLB/ASI 四大区 PPA 必须使用风险中性化（`RAM/STATISTICAL/CROWDING/FAST/SLOW/SLOW_AND_FAST`）。
