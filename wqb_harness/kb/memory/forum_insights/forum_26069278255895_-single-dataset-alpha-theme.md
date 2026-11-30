---
title: "探索Single Dataset Alpha Theme得出的一些经验"
type: forum_insight
permalink: memory/forum_insights/forum_26069278255895_-single-dataset-alpha-theme
item_id: 26069278255895
votes: 0
tags: [forum, self_correlation]
---

# 探索Single Dataset Alpha Theme得出的一些经验

## Observations
- [summary] 结合最近推出的single dataset alpha theme，我联想到了我在MAPC STAR竞赛中跑出的一些符合single dataset要求的alpha，故在此稍作梳理，相信思路也可以迁移到ASI/EUR/USA等region上。

第一种思路：使用本身可以直接预测股票收益，或者和股票未来收益有极大相关性的datafield，这种数据通常是analyst类型或model类型。以我在GLB上提交的因子为例：model30，即EPS Estimate Model中的数据衡量了预测的超额EPS（Earnings Per Share)。用model30中的数据构造的single dataset alpha都表现良好，只需使用ts_rank/ts_quantile(model30_dataset)在global上即可通过测试，缺点是这样的数据集构造出的因子很可能corr过高。

进一步探索：联想到之前中文论坛上一篇“小而稳”的帖子
https://support.worldquantbrain.com/hc/en-us/community/posts/25274425009687--Alpha%E7%81%B5%E6%84%9F-Template-%E5%B0%8F%E8%80%8C%E7%A8%B3

我尝试跑了以下模板

`ts_quantile(ts_backfill(model30_dataset,5),252)*group_op(ts_std_dev(ts_backfill(star_rev_surprise_prediction_fq1,5),252),group)`

也能跑出若干可以提交的single dataset alpha：

第二种思路：对同一个dataset中的对应datafield进行组合。这里的“对应”可以是情绪类数据中positive与negative的对应,也可以是期权数据中看跌期权与看涨期权的对应。具体在python中的实现方式可以用replace功能：

先找到数据集中call_相关数据，再将call替换为put，此处只使用了最简单的组合方式，要探索更复杂的组合可以参照：

Machine Alpha 基础知识4：如何利用对特定数据集的专业领域知识创造Alpha 模板——以期权数据为例 – WorldQuant BRAI
- [code_template] `ts_quantile(model30_dataset)`
- [code_template] `ts_quantile(ts_backfill(model30_dataset,5),252)*group_op(ts_std_dev(ts_backfill(star_rev_surprise_prediction_fq1,5),252),group)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[SELF_CORRELATION]]
