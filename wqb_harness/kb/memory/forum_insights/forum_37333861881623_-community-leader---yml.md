---
title: "【Community Leader -因子构造 】用yml格式模板记录alpha优化过程"
type: forum_insight
permalink: memory/forum_insights/forum_37333861881623_-community-leader---yml
item_id: 37333861881623
votes: 0
tags: [forum, general]
---

# 【Community Leader -因子构造 】用yml格式模板记录alpha优化过程

## Observations
- [summary] 我在用mcp优化alpha的时候，会让ai把中间的研究过程记录下来，这样有几个好处:
1.保留研究过程，哪怕会话中断了还能继续
2.积累经验，以后优化可以参考这次的经验
3.便于对比，对比原始alpha和子alpha的区别

通常用markdown格式保留研究过程，但是python程序解析md不太方便，我想提取出所有变体的alpha_id很困难； 如果用json保存研究过程，程序提取很方便，但是人类阅读又太困难。
想到了一个折中的方案，yml格式兼具程序解析、阅读方便的优点。

以下是我定义的模板，包含几个部分：
1、原始alpha的信息
2、生成的变体的信息
3、最终的研究总结

`origin : # 原始alpha基本信息 id : ab123456 code : | - # Alpha表达式代码, 例如: rank(vwap_delay(0) - ts_mean(vwap_delay(0) , 20)) / ts_std_dev(vwap_delay(0) , 20) # AI生成的经济学含义和投资逻辑 description : | 该alpha基于价格偏离均值的程度进行排序。当当前价格显著高于历史均价时，可能存在
回调机会；反之则可能存在反弹机会。投资逻辑：均值回归策略。 # 使用的操作符列表及其功能说明 operators : - name : "vwap_delay" desc : "成交量加权平均价格，带有延迟" - name : "ts_mean" desc : "时间序列平均值" - name : "ts_std_dev" desc : "时间序列标准差" - name : "rank" desc : "横截面排名" # 使用的数据字段列表 fields : - name : "vwap_delay" dataset : "Price Volume Data" description : "成交量加权平均价格（延迟1天）" category : "技术指标" - name : "returns_1d"`
- [code_template] `rank(vwap_delay(0) - ts_mean(vwap_delay(0) , 20)) / ts_std_dev(vwap_delay(0) , 20)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
