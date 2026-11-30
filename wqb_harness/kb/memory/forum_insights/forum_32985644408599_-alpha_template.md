---
title: "从相关性的角度去构建alpha_template"
type: forum_insight
permalink: memory/forum_insights/forum_32985644408599_-alpha_template
item_id: 32985644408599
votes: 0
tags: [forum, self_correlation]
---

# 从相关性的角度去构建alpha_template

## Observations
- [summary] 模板核心理念就是从相关性来构建的，我们在挖掘强信号的因子，那么因子需要与股价或者更准确而言是市值有很强的相关性，从这个角度就可以直接构建与close 或者是与close*volume 有很强相关性的信号。

template1:

ts_corr(datafield,close,days)

ts_corr(datafield,close*volume,days)

template2:value 与 市值（cap）之间的相关性

ts_corr(datafield_value,datafield_cap,days)

template3:cash（现金流）与  value之间的相关性

ts_corr(datafield_cash,datafield_value,days)

基于以上的思路，还可以进一步扩展至字段的二阶之间的相关性，也就是ts_corr(ts_delta(datafield_a),ts_delta(datafield_b),days)也在实际的回测中得到一些正向的反馈：

截取一部分已经回测并提交成功的alpha 供大家进一步评估和思考：(图片总是上传不了)
- [code_template] `ts_corr(datafield,close,days)`
- [code_template] `ts_corr(datafield,close*volume,days)`
- [code_template] `ts_corr(datafield_value,datafield_cap,days)`
- [code_template] `ts_corr(datafield_cash,datafield_value,days)`
- [code_template] `ts_delta(datafield_a),ts_delta(datafield_b),days)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[SELF_CORRELATION]]
