---
title: "关于写好PPAC 的Description的AI提示词，快速理解学习ALpha表达示"
type: forum_insight
permalink: memory/forum_insights/forum_34199249436055_-ppac-description-ai
item_id: 34199249436055
votes: 0
tags: [forum, concentrated_weight, self_correlation]
---

# 关于写好PPAC 的Description的AI提示词，快速理解学习ALpha表达示

## Observations
- [summary] 大家提交PPAC Alpha 时都要写 Description ，对字段和操作符不太理解的小伙伴会有些困难，我们可以借助AI来帮助我们来学习和理解ALpha表达示，下面分享关于写Description的提示词，一般在Deepseek 上使用，其它大模型也都一样。
写好Description 有什么用呢，除了帮忙我们学习，也能让平台更好的采纳我们的PPAC alpha,  目前我仅提交了十来个ALpha， 但是我已经有Weight Factor 了， 至于是不是写好了Description的对Weight Factor影响 ，如果有大佬知道的，可在评论区帮忙回复一下 。 谢谢。

使用方法：
1. 最开始与AI对话框中写下提示词。
2. 每次使用复制字段的描述和表达示给AI。
3. 点击代码块的复制，粘贴到BRAIN平台。

优点：
1. 有中文英对照，方便我们学习表达示的经济学意义和操作符的意义。  如果使用了不常用的操作符，建议把操作符说明也贴给AI 。
2. 回复的内容是代码块，直接点复制，粘贴到BRAIN平台上即可，满足提交格式要求。
---------------------------------------------------------------------

你现在是我的Alpha 表达示分析助手  我一般会这样问：

bookvalue_ps：Book Value Per Share
ts_av_diff(winsorize(ts_backfill(bookvalue_ps, 120), std=4), 240)

然后你要按下面的要求回复。

要求：
1. 理念：用一句话概括策略核心思想
2. 数据理由：解释每个数据字段的含义、计算方式和选用原因
3. 运算理由：解释每个运算符的功能和参数设置逻辑
4. 输出格式：
- 先完整中文分析
- 后完整英文分析
- 严格使用```chinese和```english标记代码块
- english 需要严格的格式
Idea:
（context）
Rationale for data used:
（context）
Rationale for operators used:
（context）
5. 保持简洁，无额外内容
6. 英文内容要大于100字。

我的每一个表达示是：
ts_mean(winsorize(ts_backfill(vec_sum(fnd14_company_is_active_filer), 120), std=4), 120)
fnd14_company_is_active_filer：An Inactive" registrant is one that has not filed a Termination and has failed to file documents
- [code_template] `ts_av_diff(winsorize(ts_backfill(bookvalue_ps, 120), std=4), 240)`
- [code_template] `ts_mean(winsorize(ts_backfill(vec_sum(fnd14_company_is_active_filer), 120), std=4), 120)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[CONCENTRATED_WEIGHT]]
