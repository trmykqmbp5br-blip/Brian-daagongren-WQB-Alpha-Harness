---
title: "【Alpha灵感】FSCORE 因子：基于财报质量的多维度 Alpha 设计"
type: forum_insight
permalink: memory/forum_insights/forum_35105274113687_-alpha-fscore-al
item_id: 35105274113687
votes: 0
tags: [forum, high_turnover, low_margin]
---

# 【Alpha灵感】FSCORE 因子：基于财报质量的多维度 Alpha 设计

## Observations
- [summary] 论文标题：Value Investing: The Use of Historical Financial Statement Information to Separate Winners from Losers

作者：Joseph D. Piotroski

概述：这篇论文提出了一个简单但有效的会计基础分析方法——FSCORE。利用 9 个基于财报的二元信号衡量企业财务健康状况。研究发现，FSCORE 高分组股票未来一年有显著的超额收益，而低分组股票未来表现不佳。FSCORE 因子通过盈利能力、财务稳健性和运营效率三大维度，捕捉了市场对基本面信息反应不足的行为偏差。

数据集：
Company Fundamental Data for Equity

Alpha idea

FSCORE = 盈利能力 + 杠杆/流动性/融资 + 运营效率，共 9 项三个方面。

高 FSCORE
：财务健康，未来收益和股价更有可能上涨。

低 FSCORE
：财务状况差，未来回报偏低。

因子构建

因子设计的数据字段很多，为保持数据更新频率一致，以及符合论文每年操作一次的原则，我这里采用年更新频率的数据集
Company Fundamental Data for Equity

以下是针对论文复现的结果：

`ROA = vec_avg(fnd6_ops)/fnd6_mfma1_at; # Return on Assets CFO = fnd6_ch/fnd6_mfma1_at; # Cash Flow from Operations delta_ROA = ts_delta(ROA, 252); Acc = CFO - ROA; delta_LEVER = ts_delta(fnd6_cptnewqv1300_dlttq/fnd6_mfma1_at, 252); delta_LIQUID = ts_delta(fnd6_cptmfmq_actq/fnd6_newqv1300_dlcq, 252); EQ_OFFER = -fnd6_sstk; delta_MARGIN = ts_delta(fnd6_newa1v1300_gp, 252); delta_Asset_Turnover = ts_delta(fnd6_mfma2_revt/fnd6_mfma1_at, 252); score = (ROA > 0 ? 1 : 0) + (CFO > 0 ? 1 : 0) + (delta_ROA > 0 ? 1 : 0) + (Acc > 0 ? 1 : 0) + (delta_LEVER < 0 ? 1 : 0) + (delta_LIQUID > 0 ? 1 : 0) + (EQ_OFFER == 0 ? 1 : 0) &nb`
- [code_template] `vec_avg(fnd6_ops)`
- [code_template] `ts_delta(ROA, 252)`
- [code_template] `ts_delta(fnd6_cptnewqv1300_dlttq/fnd6_mfma1_at, 252)`
- [code_template] `ts_delta(fnd6_cptmfmq_actq/fnd6_newqv1300_dlcq, 252)`
- [code_template] `ts_delta(fnd6_newa1v1300_gp, 252)`
- [code_template] `ts_delta(fnd6_mfma2_revt/fnd6_mfma1_at, 252)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
