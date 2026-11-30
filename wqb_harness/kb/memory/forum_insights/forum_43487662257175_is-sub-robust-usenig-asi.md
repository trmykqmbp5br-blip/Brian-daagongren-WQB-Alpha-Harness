---
title: "IS汇总好看但Sub/ROBUST/USENIG失败：从ASI/D1一个真实案例拆解「收益在哪衰减」的诊断顺序"
type: forum_insight
permalink: memory/forum_insights/forum_43487662257175_is-sub-robust-usenig-asi
item_id: 43487662257175
votes: 0
tags: [forum, high_turnover, low_fitness, low_sharpe, low_robust_universe_sharpe, concentrated_weight, low_margin]
---

# IS汇总好看但Sub/ROBUST/USENIG失败：从ASI/D1一个真实案例拆解「收益在哪衰减」的诊断顺序

## Observations
- [summary] 很多 alpha 在 REGULAR 模拟里 Sharpe/Fitness 都不错，但换到 Investability Constrained 或 Max Trade ON 之后指标大幅缩水，我最近在 ASI/D1 上遇到一个具体案例，把它拆开看后发现大多是流动性约束而非信号失效。
案例
：ASI/D1/MINVOL1M，表达式为 if_else(greater(ts_regression(ts_backfill(fnd17_sphsca,66), ts_step(1), 66, lag=0, rettype=1), 0), ts_target_tvr_decay(rank(ts_backfill(fnd17_sphsca,66)), lambda_min=0.0, lambda_max=0.9, target_tvr=0.05), nan)。
IS 层 Sharpe 1.00 / Fitness 0.66 / Margin 0.0068，但有两个 Fail 很典型：
• LOW_ASI_JPN_SHARPE = 0.38（limit 1）—— 单日本子市场就拖累
• LOW_ROBUST_UNIVERSE_SHARPE = 0.68（limit 0.9）—— 换 robust universe 后衰减约 1/3
这说明同一表达式在样本外/子市场/换 universe 时的衰减速度，比单看 IS 汇总要快得多。我的处理流程：
1. 先把 region 拆成子市场逐一看（ASI 就是 JPN/KOR/TWN/HKG/IND 各看一遍），找出是哪一两个市场贡献了大部分收益；
2. 再看 Robust Universe 那一列：如果 robust Sharpe 只有 IS Sharpe 的 0.6~0.7 倍，通常意味着信号过度依赖某些高流动性的龙头股或少数行业，换成更广的 universe 后便稀释了；
3. 最后才做参数层面的修复，比如放宽中性化、换更长窗口，而不是一上来就调 decay 或 truncation。
核心观点：先把「收益从哪来、在哪不work」定位清楚，再做参数修复。否则很容易在某个子市场 Fail 上反复调参数，浪费回测额度。
- [code_template] `if_else(greater(ts_regression(ts_backfill(fnd17_sphsca,66), ts_step(1), 66, lag=0, rettype=1), 0)`
- [code_template] `ts_target_tvr_decay(rank(ts_backfill(fnd17_sphsca,66)), lambda_min=0.0, lambda_max=0.9, target_tvr=0.05), nan)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
