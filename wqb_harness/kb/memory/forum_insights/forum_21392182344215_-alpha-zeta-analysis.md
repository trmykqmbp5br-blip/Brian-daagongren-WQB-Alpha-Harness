---
title: "【Alpha灵感】Zeta Analysis"
type: forum_insight
permalink: memory/forum_insights/forum_21392182344215_-alpha-zeta-analysis
item_id: 21392182344215
votes: 0
tags: [forum, general]
---

# 【Alpha灵感】Zeta Analysis

## Observations
- [summary] Paper: Zeta Analysis

Link:
https://pages.stern.nyu.edu/~ealtman/ZETA-Analysis.pdf

什么是 Zeta 模型？
Zeta 模型是一种数学模型，用于估计上市公司在两年内破产的可能性。 该模型产生的数字称为公司的 Z 分数（或 zeta 分数），被认为是未来破产的合理准确预测指标。

该模型由纽约大学金融学教授爱德华·奥尔特曼 (Edward I. Altman) 于 1968 年发表。 由此产生的 Z 分数使用多个公司收入和资产负债表值来衡量公司的财务健康状况。

Zeta 模型告诉您什么？
Zeta 模型返回一个数字，即 z 分数（或 zeta 分数），代表公司在未来两年内破产的可能性。 z 分数越低，公司破产的可能性就越大。 Zeta 模型的破产预测准确度范围从破产前一个时期的 95% 以上到之前五个年度报告期间的 70%。
第一的

Z 分数存在于所谓的歧视区，这表明公司破产的可能性。 z分数低于1.8表明有可能破产，而分数大于3.0则表明未来两年不太可能发生破产。 z 分数在 1.8 到 3.0 之间的公司处于灰色地带，破产的可能性很小。

Z > 2.99 -“Safe” Zones

1.81 < Z < 2.99 -“Grey” Zones

Z < 1.81 -“Distress” Zones

对于私营企业、新兴市场风险和非制造工业等特殊情况，存在不同的 z 分数公式和 zeta 模型。

Zeta模型由纽约大学教授Edward Altman于1968年开发。该模型最初是为上市制造公司设计的。 该模型的后续版本是为控股私营公司、小型企业和非制造业公司以及新兴市场开发的。

我注意到创建因素 A、B、C、D、E 的数据字段都在基本数据集中。然而，在 Brain 上进行测试后，我意识到要使这个模型有效，Zeta 模型必须成为公共 alpha 的触发条件：-ts_delta(close,days)

A = working_capital/assets;

B = retained_earnings/assets;

C = ebitda/assets;

D = equity/liabilities;

E = sales/assets;

S = 1.2*A+1.8*B + 3.0*C + 0.6*D + E;

除此之外，我还需要更改得分函数中的系数以实现可发送的 alpha
- [code_template] `ts_delta(close,days)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
