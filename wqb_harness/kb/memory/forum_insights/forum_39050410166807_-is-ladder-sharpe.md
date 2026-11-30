---
title: "关于IS ladder sharpe优化的一点实践经验"
type: forum_insight
permalink: memory/forum_insights/forum_39050410166807_-is-ladder-sharpe
item_id: 39050410166807
votes: 0
tags: [forum, high_turnover, low_fitness, low_sharpe, low_margin]
---

# 关于IS ladder sharpe优化的一点实践经验

## Observations
- [summary] 最近在跑JPN，经常遇到IS ladder sharpe偏低的情况，就像下面这个因子

ts_delta(ts_product(winsorize(ts_backfill(oth335_combined_all_region_mind, 60), std=2), 3), 352)，结果看起来还凑活（有待优化），但是在IS ladder sharpe这一指标上差了很多。

面对这种问题有没有办法去优化呢？我先尝试问了问AI，他给出了以下建议：1.基础优化：调整时间窗口和缩尾参数；2.信号增强：添加动量或质量因子；3.风险控制：设置换手率和波动率限制；4.组合测试：与其他因子组合测试；5.稳健性验证：在不同市场环境下测试。在这些建议中，基础优化在前期已经做了，并没有明显改善，对于2和4，本人才疏学浅未敢尝试，然后尝试了不同的风险和市场中性化，但也没有明显效果。

因为这个因子本身margin比较低，不知道是不是因为无法覆盖换手交易费用导致的这个错误，这也是一个值得讨论的问题，如果有大神了解，也希望在评论区指导一下。下面我说一下我的改进方法，在这里对原来的因子做了ts_rank时间序列排序，参数写了120，测试结果显示，IS ladder sharpe有了较大提升，同时sharpe和fitness都有提升，显然这是一个很好的结果，在此基础上我尝试调节参数寻找一个最优解，大概在180时最优，IS ladder sharpe达到1.24，但是仍然不达标。

我选择加power操作符进行进一步优化，对表现好的股票加大权重，结果也是不负众望，成功将IS ladder sharpe提升到1.58以上，并且整体表现也没有恶化。

使用power（ts_rank（alpha））的策略显著提升了指标，虽然没有大范围尝试，但还是想分享出来大家一起讨论一下，希望大神们不吝赐教，谢谢！
- [code_template] `ts_delta(ts_product(winsorize(ts_backfill(oth335_combined_all_region_mind, 60), std=2), 3), 352)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
