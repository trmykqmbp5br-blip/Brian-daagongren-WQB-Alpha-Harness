---
title: "【数据集探索】analyst_base_ref：一致预期字段怎么挖，先分层再找路"
type: forum_insight
permalink: memory/forum_insights/forum_43323127632151_-analyst_base_ref
item_id: 43323127632151
votes: 0
tags: [forum, high_turnover, low_sharpe, low_2y_sharpe]
---

# 【数据集探索】analyst_base_ref：一致预期字段怎么挖，先分层再找路

## Observations
- [summary] analyst_base_ref（Analyst Estimates Base Reference）今年3月才上线，USA/TOP3000/D1，目前几乎没人测过，拥挤度低，值得先挖。字段可以分三层看：

【第一层：consensus 快照】
分 annual 和 quarterly 两套，含 mean/median/high/low/stddev、num_estimates、surprise_percentage、consensus_vs_actual_diff。关键差别在覆盖率：quarterly 系约90%，annual 系只有约37%。想快点出活，先围着 quarterly 转。

【第二层：修订对】
prior_estimate_value 和 revised_estimate_value 是最近一次修订的前后值，天然对应"上调/下调"。但覆盖率只有16%/27%，太稀疏，直接进表达式会大面积NaN。要么 backfill 后再用，要么只当条件信号——有修订的那几天才交易。

【第三层：辅助 MATRIX】
shares 和 dilution_adjustment_ratio 用来对齐股本和稀释口径；last_close_price 能把 per-share 口径的估计转成收益率口径做横截面比较，别拿绝对值比大小。

因子方向给三条：
① 修订动量：revised−prior，或 consensus 的时序变化。默认"上调做多"，但极性建议自己回测验证，分行业可能反转；
② 分歧：stddev/mean 或 (high−low)/mean 度量分析师分歧，多数时候负向定价，也可当风险过滤层；
③ 意外漂移：surprise_percentage、vs_actual_diff 是实际值落地后才更新的字段，天然滞后，赚的是信息消化慢的钱，适合叠 decay 拉长持有。

两个工程坑：
1）这类比值字段厚尾明显，同字段上 rank() 往往比 zscore() 换手更低、PC 更稳，先 winsorize 再对比两种处理；
2）surprise 类信号分年度波动大，别只盯全期 Sharpe，把近两年单独拎出来看，再决定要不要提交。
- [code_template] `rank() 往往比 zscore()`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
