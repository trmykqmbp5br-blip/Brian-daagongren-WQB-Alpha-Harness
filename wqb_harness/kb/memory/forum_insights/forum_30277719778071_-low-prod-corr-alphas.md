---
title: "更多的分组，更多的low prod corr alphas"
type: forum_insight
permalink: memory/forum_insights/forum_30277719778071_-low-prod-corr-alphas
item_id: 30277719778071
votes: 0
tags: [forum, general]
---

# 更多的分组，更多的low prod corr alphas

## Observations
- [summary] 最近尝试了EUR的新universe TOP2500，能跑出很多好的alpha，但是 prod corr 较高，于是我尝试在二阶段加入更多的分组，找到了一些corr较低的alpha（0.6以下）

首先是一些新的buckets

这三个分组是之前邮件中推荐的，实测很好用。但是我不是很懂他们的具体含义，懂的大佬们可以在评论区帮我解释下，十分感谢

`volatility_group = "bucket(rank(ts_std_dev(returns, 20)), range='0.1, 1, 0.1')"  # new liquidity_group = "bucket(rank(close*volume), range='0.1, 1, 0.1')"  # new sector_asset_group = "bucket(group_rank(assets, sector), range='0.1, 1, 0.1')"  # new`

获取全部的Group字段

你可以在 Data -> Browse all fields 中，选择全部的 groups

但是这有一个问题，他有1500个，这也太多了，如果暴力全部用，组出来的alpha数量轻松达到百万，所以可以用 coverage 筛选，通常是大于 80%、90%，EUR差不多40~50个达标，其他一些 region，比如 USA，筛完还是很多，可以尝试进一步筛，比如挑选users、alphas较少的，很有可能找到corr较低的alpha

不过有一点要注意的是，有的分组是什么电话号码、数量这些（比如USA pv64），会导致回测报错，并且也没有什么意义，可以考虑过滤掉。

下面是获取全部 group fields 代码

`def get_group_datafields(): url = api.data_fields.format( instrument_type=df.instrument_type, region=df.region, delay=df.delay, universe=df.universe, ) url += "&offset={x}&type=GROUP&coverage>0.8" print(url.format(x=0)) s: requests.Session = login() count = s.get(url.format(x=0)).json()["count"] datafields_list = [] for x in range(0, count, 50): datafields = s.get(url.format(x=x)) datafields_list.append(datafields.json()["results"]) &nb`
- [code_template] `bucket(rank(ts_std_dev(returns, 20)), range='0.1, 1, 0.1')" # new liquidity_group = "bucket(rank(close*volume), range='0.1, 1, 0.1')`
- [code_template] `bucket(group_rank(assets, sector), range='0.1, 1, 0.1')`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
