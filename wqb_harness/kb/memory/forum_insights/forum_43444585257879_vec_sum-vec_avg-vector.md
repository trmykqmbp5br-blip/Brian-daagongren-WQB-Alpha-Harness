---
title: "vec_sum 还是 vec_avg：拿到 VECTOR 字段，先回答这个问题再写表达式"
type: forum_insight
permalink: memory/forum_insights/forum_43444585257879_vec_sum-vec_avg-vector
item_id: 43444585257879
votes: 0
tags: [forum, general]
---

# vec_sum 还是 vec_avg：拿到 VECTOR 字段，先回答这个问题再写表达式

## Observations
- [summary] 前几天看到一篇「和AI学点手搓小知识」的帖子，讲 macro27（招聘）字段的 vec 操作符解析，里面对计数类字段为什么该用 vec_sum 而不是 vec_avg 讲得很透。配合另外两篇用到 vec_avg 的帖子一起看，正好把「拿到一个 VECTOR 字段，第一个决定该做什么」这件事说全了，整理出来。

先说背景。Matrix 字段是「一只股票一天一个数」，rank、ts_rank 那类算子直接吃；VECTOR 字段不一样——同一只股票同一天，底下挂着一叠记录。macro27 的招聘数据里，一条记录带着 mcr27_zip、mcr27_country，说明切片是「地点/岗位」，不是「公司一天一个值」。不先把这叠记录压掉，表达式直接废，这不是字段坏了，是类型链没接上。

vec_* 聚合做的事，就是把一叠记录压成一天一个数。关键在于：怎么压，取决于你要的经济含义。

第一个例子：计数类用 sum，别用 avg。num_jobs_active 描述的是在招岗位条数，你要的公司级信号是「这家一共挂了多少岗」。vec_sum 是加总，vec_avg 是每条记录的平均——帖子里那个对照很直观：开 20 个点各招 1 人，和开 2 个点各招 1 人，avg 一样，sum 差 10 倍。招工强度这个信息，avg 一压就没了。vec_max 更歪：只留下最忙的那一个 zip，把全国扩张的事实整个丢掉。

第二个例子：时长类才轮到 avg。mean_days_job_active 是「岗挂了多久」，对天数求和没有经济含义——10 个岗各挂 5 天，sum 出来 50，不等于 50 天难招。这里 vec_avg 的「典型空岗持续时间」才是人话。

第三个例子对照着看更有意思。另一篇征文帖做维基百科浏览量的注意力信号，snt7_all_languages_views 也是 VECTOR，作者压平用的是 vec_avg——它要的是「注意力的典型水平」，不是记录条数。同一个算子族，一个选 sum 一个选 avg，两个都对：聚合方式跟着字段语义走，不跟着习惯走。

还有两个容易踩的细节。一是别看到字段名带 company 就当 Matrix 用——mcr27_company_jobsactive 语义已经是公司级计数，类型仍然是 VECTOR，照样要先 vec_* 才能进 MATRIX 算子。二是稀疏字段做除法记得 +1：num_jobs_removed 某天全为 0 时会除零，招聘这类数据很稀疏，这不是防御式编程的洁癖，是会直接炸回测的事。

帖子里还点了一个「流和存量」的区分，值得单独记：num_jobs_active 是库存（今天还挂着的岗），num_jobs_created / num_jobs_removed 是进出的流。created 比 removed 大是扩张，反之收缩。但 removed 不等于招到了人——描述写的是 removed/deleted，可能录用、可能撤岗、可能过期。所以那个比值衡量的是「岗位流水的净扩张」，不是雇佣速度。想要「招到有多快」，更接近时长字段的语义。库存可以单独看变化，ts_delta(vec_sum(num_jobs_active), 22) 就是库存一个月变了多少——和 created−removed 在理想记账下应该接近，实际因为切片、删岗定义、更新频率，两路经常对不齐，这恰好说明流和存是两个不同的 alpha。

最后，聚合只是类型链的第一环。公司级的 vec_sum 出来之后，截面比较最好还是 group_rank(..., densify(industry))——招聘是行业现象，零售旺季大家一起招，比「相对同行多招还是少招」才有信息，绝对岗数基本是市值和行业的代理变量。

落到清单上，拿到一个 VECTOR 字段，先回答三个问题再动手：一是这叠记录的切片是什么——地点、语言、岗位还是时间；二是要的是存量、流量还是典型水平——分别对应 sum、sum 差分和 avg；三是缺失和稀疏有多严重——除法要不要 +1。三个问题答完，聚合算子基本就自己选出来了。
- [code_template] `ts_delta(vec_sum(num_jobs_active), 22)`
- [code_template] `group_rank(..., densify(industry))`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
