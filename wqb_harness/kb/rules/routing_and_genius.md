# 赛道、金字塔与 Genius 六维

## 1. PPA 与 ATOM 双标
- `[Power Pool + ATOM]` 双标 alpha **不占**纯 PPA 的每日 1 个 / 每月 10 个提交限制
  （forum_insights_13 / 44941181410455、44770798147735）。
- ATOM 免 `IS-LADDER` 严刑；低换手 (<30%) 阈值再打 **0.85 折**做适配
  （`quick_mode.promote_ra_atom_limit_discount`，settings.yaml 为准）。

## 2. Pyramid 分布
- 每个 Pyramid 桶 = `region × delay × category`。**站满 3 个即切换到新桶**，
  不要在同一桶里堆到 6 个以上（forum_insights_02 / 04 / 09 / 13-44652372076183）。
- 单 Alpha 最多 **2 个数据类别**；单数据集 / 单区域占比 **<= 30%**。
- **Lesson 61（PPA 强制分流陷阱，KB 45027857179415）**：D1 股票 Alpha 只要
  **唯一算子 <= 8 且 唯一非分组字段 <= 3**，无论 check 时指定什么通道，**平台都会按
  PPA 路由**；当天 PPA 配额用完后直接报 **HTTP 403**。因此 `PURE_ATOM` / `PYRAMID_RA`
  必须满足 `unique_ops > 8` 或 `non_group_fields > 3`（常规 10~15 算子、4~6 字段）。
- 计数口径：**唯一算子数**（不是调用次数）。`ts_backfill` / `group_backfill` 免计；
  `market/sector/industry/subindustry/country/exchange` 六个分组字段不计入字段数
  （KB 42973293006231、44529018842775、45243923553815）。
- 平台的 `operatorCount` 字段是**调用总次数**（含豁免），不要拿它当「唯一算子数」用
  （KB 44865497657367）。

## 3. ATOM 的隐式破坏
- `inst_pnl()` / `convert()` 会隐式引入 `pv1`，从而**破坏 ATOM 单数据集资格**。
- 需要 ATOM 时改用显式字段运算，不要把这两个算子当作“免费转换”。

## 4. Genius 六维计数
- `ts_backfill` / `group_backfill` **免计**算子数（仍计入字段）。
- 公式内直接写 `industry` / `sector` 会拉高 `Fields per Alpha`；
  优先用 `settings.neutralization` 做中性化。
- `Fields used` 跨区同名**不重复计**。
- 平均算子数、平均字段数是被 Genius 稀释惩罚的分母 —— 这正是 Station 3 必须做
  **提交前去冗余消融**的原因（`compress-expr` + 逐项删除测试）。
