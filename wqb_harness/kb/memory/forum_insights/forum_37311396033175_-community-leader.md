---
title: "【Community Leader -因子构造】逆向推导提示词和workflows，提高mcp的产出效率, 让AI提供一个设计表达式的原则"
type: forum_insight
permalink: memory/forum_insights/forum_37311396033175_-community-leader
item_id: 37311396033175
votes: 0
tags: [forum, high_turnover]
---

# 【Community Leader -因子构造】逆向推导提示词和workflows，提高mcp的产出效率, 让AI提供一个设计表达式的原则

## Observations
- [summary] 起因：mcp给出的表达式经济学逻辑不明确。。。优化的过程像是在拟合。。。

解决思路：挑选一个模板产出的5个表达式，其中4个表达式回测性能很差，1个表达式回测的性能符合或接近提交标准，给出具体的字段含义和运算符的定义，然后让AI来对5个表达式打分，给出判断的依据。然后根据依据，让AI给出设计表达式的原则。

## 总结：设计检查清单

在完成一条Alpha表达式后，可以用以下问题进行自我检查：

1. **数据质量**：是否处理了缺失值和异常值？
2. **信息聚合**：如果有多源数据，聚合方式是否有经济学理由？
3. **标准化**：是否做了适当的时间序列或截面标准化？窗口选择是否匹配数据周期？
4. **平滑与换手**：是否考虑了信号的平滑需求？换手率是否在合理范围？
5. **策略差异化**：信号方向是否与主流策略有足够的区分度？
6. **可解释性**：能否用一句话描述这个策略在做什么？

一条符合提交标准的Alpha，通常能够对以上每个问题给出肯定的答案。

以下是和AI沟通的示例， gemini3：

### User Input

以下5条表达式，有1条回测的结果符合worldquant Brain提交标准的，其余4条不符合。 现在，请分析表达式的经济学逻辑和量化领域的逻辑，然后给5个表达式进行评分。
运算符的参考： @[data/Operators/w01_regular_operaters.json]
回测参数：region=GLB, universe=TOPDIV3000, delay=1

1. ts_decay_exp_window(ts_zscore(vec_avg(anl4_dez1advancedqfv4_est), 126), 22)
字段说明：anl4_dez1advancedqfv4_est:Estimation value
2. -ts_zscore(ts_backfill(vec_avg(anl4_detailrecv4_est), 120),  66)
字段说明：anl4_detailrecv4_est: Estimation value for recommendation detail。
3. ts_decay_exp_window(ts_rank(vec_min(prior_estimate_value_2), 126), 22)
字段说明：prior_estimate_value_2:Previous value of the broker's estimate before revision.
4. ts_sum(ts_std_dev(vec_min(anl4_dez1basicqfv4_est), 126), 5)
字段说明：anl4_dez1basicqfv4_est:Estimation value
5. ts_sum(ts_zscore(vec_min(anl4_dez1advancedsafv4_est), 126), 22)
字段说明：anl4_dez1advancedsafv4_est:Estimation value

*Viewed [w01_regular_operaters.json](file:///Users/zhuo/Documents/machine_alphas/data/Operators/w01_regular_operaters.json) *

### Planner Response

Based on my understanding of the operators and the alpha expressions provided, let me analyze each expression from both **economic logic** and **quantitative logic** perspectives, then provide a scoring.

---

## 表达式分析与评分

### 表达式 1️⃣
```
ts_decay_exp_window(ts_zscore(vec_avg(anl4_dez1advancedqfv4_est), 126), 22)
```
**字段**: `anl4_dez1advancedqfv4_est` - 高
- [code_template] `ts_decay_exp_window(ts_zscore(vec_avg(anl4_dez1advancedqfv4_est), 126), 22)`
- [code_template] `ts_zscore(ts_backfill(vec_avg(anl4_detailrecv4_est), 120), 66)`
- [code_template] `ts_decay_exp_window(ts_rank(vec_min(prior_estimate_value_2), 126), 22)`
- [code_template] `ts_sum(ts_std_dev(vec_min(anl4_dez1basicqfv4_est), 126), 5)`
- [code_template] `ts_sum(ts_zscore(vec_min(anl4_dez1advancedsafv4_est), 126), 22)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
