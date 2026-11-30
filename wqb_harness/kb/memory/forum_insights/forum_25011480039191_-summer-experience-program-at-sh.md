---
title: "【Summer Experience Program at Shenzhen】Training Gains and Challenges"
type: forum_insight
permalink: memory/forum_insights/forum_25011480039191_-summer-experience-program-at-sh
item_id: 25011480039191
votes: 0
tags: [forum, general]
---

# 【Summer Experience Program at Shenzhen】Training Gains and Challenges

## Observations
- [summary] From July 15th to 19th, 2024, I had the privilege of participating in the five-day BRAIN Summer Quantitative Boot Camp held in Shenzhen. Faced with the challenge of insufficient alpha production prior to the training, my colleague Ding and I quickly formed a team and set clear learning objectives for the camp:

- To establish and strengthen a Human-Machine Research Framework

- To combine ideas and templates to identify alphas that can be submitted in GLB

- To refine alpha templates to identify alphas that can be submitted in USA or CHN

- To learn from the experiences and best practices of o
- [code_template] `signed_power(ts_backfill(vec_avg(nws12_prez_4l),512)*(1+rank(volume)),2)`
- [code_template] `ts_rank(ts_backfill(vec_sum(fnd21_allcategories_articlevolumettm),63),250)`
- [code_template] `ts_rank(ts_backfill(anl11_2_gse,63),250)`
- [code_template] `ts_corr(rank_article_volume, rank_esg_score,250)`
- [code_template] `group_rank(rank_article_volume, rank(cor))`
- [code_template] `bucket(rank(anl15_s_cal_fy2_mean), range="0.1,1,0.1")`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
