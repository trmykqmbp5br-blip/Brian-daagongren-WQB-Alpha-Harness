---
title: "提升Check Submission效率的实践：基于Jaccard相似度去除冗余表达式"
type: forum_insight
permalink: memory/forum_insights/forum_28555460586391_-check-submission-jaccar
item_id: 28555460586391
votes: 0
tags: [forum, high_turnover, low_fitness, low_sharpe, self_correlation, low_margin]
---

# 提升Check Submission效率的实践：基于Jaccard相似度去除冗余表达式

## Observations
- [summary] 由于目前仍处于新手村，我的回测主要依赖于老师课堂上分享的一些一阶、二阶和三阶模板。随着回测次数的增多，我发现某些能够产生良好信号的
`datafield`
在不同的设置下，依然能给出相似的指标结果。因此，回测后常常会出现20多个看似符合条件的Alpha，但实际上能提交的只有4、5个，这导致了大量的时间浪费。

在阅读了XZ23611关于提高Check Submission效率的分享后，我深受启发。他通过PNL计算自相关性的方法非常巧妙，但对我而言，实际操作起来稍显复杂。经过思考，我认为产生高度自相关性的主要原因是表达式之间的相似性。于是，我采用了一种相对简单的方式，通过计算每个alpha表达式的Jaccard相似度，若相似度超过某个阈值，则只保留其中
`sharpe`
值较高的那个。当然，也可以根据其他指标来决定保留哪些表达式。具体实现的代码部分如下，

`# 通过计算表达式的相似度来去掉相似性高的alpha,可以根据不同的指标（sharpe, turnover, fitness, margin）保留想要优化的那个指标下的alpha expressions = [row[1] for row in th_tracker] def extract_elements(expression): """ 提取表达式中的操作符和数据字段并返回一个集合。 例如：'ts_corr(close, volume, 20)' -> {'ts_corr', 'close', 'volume', '20'} """ # 简单地通过符号分割表达式 elements = set(expression.replace('(', ' ').replace(')', ' ').replace(',', ' ').split()) return elements def jaccard_similarity(set1, set2): """计算两个集合的 Jaccard 相似度""" intersection = len(set1 & set2)  # 交集 union = len(set1 | set2)         # 并集 return intersection / union if union != 0 else 0 # 计算每对表达式的 Jaccard 相似度 threshold = 0.75  # 设置一个相似度阈值，想要保留的多就设置高一些，0.75是我用起来比较合适 selected_rows = [] # 记录所有已经被选择的表达式索引 selected_indices = [] for i in range(len(expressions)): set1 = extract_elements(expressions[i]) is_similar = False for j in selected_indices: set2 = extract_elements(expressions[j]) similarity = jaccard_similarity(set1, set2) if similarity > threshold: # 比较 sharpe，保留数值较大的那一行 if`
- [code_template] `ts_corr(close, volume, 20)' -> {'ts_corr', 'close', 'volume', '20'} """ # 简单地通过符号分割表达式 elements = set(expression.replace('(', ' ').replace(')', ' ')`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
