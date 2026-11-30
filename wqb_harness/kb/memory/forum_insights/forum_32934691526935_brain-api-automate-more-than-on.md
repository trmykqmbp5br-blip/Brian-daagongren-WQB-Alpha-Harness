---
title: "Brain API: Automate more than one variable call(datafield on your framework)"
type: forum_insight
permalink: memory/forum_insights/forum_32934691526935_brain-api-automate-more-than-on
item_id: 32934691526935
votes: 0
tags: [forum, general]
---

# Brain API: Automate more than one variable call(datafield on your framework)

## Observations
- [summary] Just thought sharing to whom it may help::
Its way to much simpler after having identified a framework one wants to work with. Worldquant has brought the API and Brain Labs at our disposal, to get a very good clear picture of the datasets we are using , more visualizations capabilities and better data ingestion and analytics.
Some quick slight code alter when you have a framework that works with different datasets and you want to loop via the datasets.

Here is some code you can add to the recently updated  Brain-API codebase  and be able to filter.

An instance of China:
Attimes model175 datafields and fundemental27,fundamental28 can be working pretty well on a given signal as there is so much correlation on the impact it makes.
You can do an addition to ensure you are able to randomly select from your loop as below.
# Cell 1 defining the datafields to use during your simulation.

dataset_id = "fundamental28"

dataset_id2= 'model175'

dataset_id

dataset_id2

# Cell 2 defining the expression on where you need to do the alteration:

expression_list= [f'alpha = trade_when(group_rank({x}, country)>0.3, ts_rank( {y},240)  * rank(-ts_delta({x}, 2)), -1);group_neutralize(quantile(alpha), industry)'

for x, y in zip(

hf.get_datafields(s, region="CHN", universe="TOP2000U",                                                 dataset_id=dataset_id).id.values.tolist(),

hf.get_datafields(s, region="CHN", universe="TOP
- [code_template] `trade_when(group_rank({x}, country)>0.3, ts_rank( {y},240) * rank(-ts_delta({x}, 2)), -1)`
- [code_template] `group_neutralize(quantile(alpha), industry)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
