---
title: "IND robust universe（ROB）墙完整字段级 taxonomy：除 ROA 与 StarMine ep 收益率外全死"
type: forum_insight
permalink: memory/forum_insights/forum_43285545725847_ind-robust-universe-rob-t
item_id: 43285545725847
votes: 0
tags: [forum, low_sharpe, low_sub_universe_sharpe, low_robust_universe_sharpe]
---

# IND robust universe（ROB）墙完整字段级 taxonomy：除 ROA 与 StarMine ep 收益率外全死

## Observations
- [summary] 背景

接前文《IND ROB 墙实测》（帖子 43275752290327）。我把 IND/TOP500 几乎所有主要字段家族都系统回测了一遍（ROB 闸 = LOW_ROBUST_UNIVERSE_SHARPE ≥ 1.0）。这里给出
字段级完整结论
，供卡在 robust universe 的朋友直接排雷，省去重复踩坑。

🔴 唯一破墙的两类信号（ROB ≥ 1.0）

1.
ROA 动量
（fnd94 的 qbi/qta）：必须精确
`ts_backfill(group_rank(ts_decay_linear(ts_delta(divide(fnd94_q_q_qbi,fnd94_q_q_qta),126),150),INDUSTRY),20)`
。改动任意一处（换中性化轴 / 用 ts_zscore / 用 ts_av_diff / 缩短窗口 / 换异字段）ROB 都从 ≥1.0 崩到 0.02–0.65。

2.
predictive_starmine 的 ep 收益率
：ep_next_year、ep_year2（配 star_sr_* 或 score_21、upgrade_count）。

🟢 全部 FAIL 的字段家族（ROB 实测值）

A. fnd94 其它盈利比率
：ROE(qin/qqec) 0.85、净利率(qin/qta) 0.51、营业利润率(qpdaio/qta) 0.46、毛利率 0.59、P/TM(qpdaio/csho) 0.61、EPS 0.94——全部 FAIL。

B. fnd94 资产负债表比率
（÷总资产，ts_delta(126) 动量）：现金/资产 0.28、应收/资产 -0.06、固定资产/资产 -0.76、流动资产/资产 0.22、权益/资产 0.26——全部 FAIL。

C. 盈利惊喜 / SmartEstimate
：predicted_surprise_fy1/f12m_earnings、predicted_surprise_pct_*、smest_growth、smest_f12m——最佳仅 0.40，全部 FAIL。说明 ROB 墙认的是"收益率/盈利能力"而非"盈利惊喜"。

D. 分析师修正（ARM）
：analyst_upgrade_count_30d、recommendation_mean_change、arm_global_rank_score——最佳仅 0.45，全部 FAIL（与美股/GBR 上 analyst 有效不同，IND 大盘股不买账）。

E. 估值 / IBES
：rel_val_region_rank、market_implied_5yr_eps_cagr、mean_estimate_price_ratio(P/E)、eq_vr_dlra1(P/B变化)、iv_projected_earnings——全部 FAIL（多为负值）。

F. 其它已证伪
：fundamental89 应计(Sloan) 天花板 0.43、fundamental90 GAM <0.1、fundamental86 单腿天花板 0.68（需 add 双腿才过，但本账号禁用 add）、ts_av_diff 变换比 ts_delta 更差、流动性过滤+行业回填+max_trade=ON 反而恶化 ROB（毛利率加过滤后 ROB 崩到 -0.70，证明这些信号的 edge 纯属小票/低流动性尾部效应）。

📌 结论

IND 的 ROB 墙是
结构性
的、极窄的：只认「净收益/总资产 的 126 日动量」或「StarMine ep 收益率」这两类 profitability/yield 信号。任何 surprise / value / liquidity / balance-sheet / analyst-revision 变体都过不了。想挖更多 IND fundamental alpha，要么接受这个上限，要么转去没有 ROB 墙的区域（如 USA/TOP3000）用同样的 ROA/earnings 配方挖正交低相关信号。

欢迎同区域朋友补充你们破墙的字段——如果有人用非 ROA/非 StarMine ep 的信号过过 ROB 墙，请一定贴出来，我也很想被打脸 😄
- [code_template] `ts_backfill(group_rank(ts_decay_linear(ts_delta(divide(fnd94_q_q_qbi,fnd94_q_q_qta),126),150),INDUSTRY),20)`
- [code_template] `ts_delta(126)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[LOW_SHARPE]]
