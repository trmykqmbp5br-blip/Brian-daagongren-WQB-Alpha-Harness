---
title: "[BRAIN TIPS] Improve your alphas with the right settings"
type: forum_insight
permalink: memory/forum_insights/forum_14739001014167_-brain-tips-improve-your-alphas
item_id: 14739001014167
votes: 0
tags: [forum, concentrated_weight]
---

# [BRAIN TIPS] Improve your alphas with the right settings

## Observations
- [summary] What are the current available simulation settings in BRAIN?

You can check the following link for more detailed documentation:
settings
. Some particular configurations which will have great impact on your alphas’ performance are “Delay”, “Decay”, “Truncation”, “Neutralization”.

How each simulation settings effect alpha performance?

Let’s implement an alpha idea where we weight the stocks by its company dividend yield for a month:

ts_zscore(mdf_yld,20)

With settings:

start_img_
https://support.worldquantbrain.com/hc/user_images/vcZhM2vH4pfBlpihtcGJVw.png_end_img

We have the following performance metrics:

start_img_
https://support.worldquantbrain.com/hc/user_images/b_O_9_uztxumdUuOktRyLg.png_end_img

Here we will experiment with some different settings to see how the performance metrics is effected:

*Green: mean the metric becomes better, Red: mean the metric becomes worse, Blue: mean the metric doesn’t change much.

Please note that the above results served as a suggestion, it is not meant to be a strict guideline on how you should choose your simulation settings. Because each alpha idea will have a different suitable settings.

Even though, simulation settings rely on how you implement alpha ideas.
A general rule of thumb is neutralizing your alpha into a smaller bu
- [code_template] `ts_zscore(mdf_yld,20)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[CONCENTRATED_WEIGHT]]
