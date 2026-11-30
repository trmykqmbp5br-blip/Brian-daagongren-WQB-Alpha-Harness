---
title: "【实战心得】算子“副作用”的一次检查：ts_decay_linear 和 ts_mean 的结果差异比想象中大"
type: forum_insight
permalink: memory/forum_insights/forum_42944713407127_-ts_decay_line
item_id: 42944713407127
votes: 0
tags: [forum, high_turnover, low_sharpe]
---

# 【实战心得】算子“副作用”的一次检查：ts_decay_linear 和 ts_mean 的结果差异比想象中大

## Observations
- [summary] 概述：

很多模板里“平滑”步骤默认使用 ts_mean，但偶然一次对比发现，把 ts_mean 换成 ts_decay_linear 后，同一个因子的 Sharpe 从 1.4 降到了 0.9，而 Turnover 只降了不到 10%。这引发了一个疑问：到底在什么场景下应该用 ts_mean，什么场景下应该用 ts_decay_linear？差异仅仅在于“衰减”吗？

一、一次简单的对比实验

选了三个结构不同的因子，分别做两个版本：一个用
`ts_mean(x, 20)`
，一个用
`ts_decay_linear(x, 20)`
，其他所有设定完全一致。

结果：

因子A（信号变化较慢，如基本面类字段）：
两个版本差异不大，Sharpe 差距在 0.1 以内

因子B（信号变化较快，如量价类字段）：
ts_mean 版本 Sharpe 1.5，ts_decay_linear 版本 Sharpe 1.0，差距明显

因子C（信号稀疏，如事件型字段）：
ts_mean 版本几乎无信号，ts_decay_linear 版本反而有微弱信号

二、差异背后的两个原因

1. 平滑方式不同，提取的信息不同

ts_mean 对所有历史点等权处理，提取的是“过去一段时间的平均水平”。当一个字段的数值波动不大时，这个平均值能代表其真实状态。

ts_decay_linear 给近期数据更高权重，提取的是“最近的变化趋势”。如果字段本身变化较快，这个趋势可能比整体均值更有预测力——但如果字段本身不嘈杂，ts_decay_linear 反而可能放大近期噪声，拉低 Sharpe。

2. 对缺失值的响应不同

ts_mean 在窗口内有缺失值时，会基于已有数据计算平均值，结果相对稳定。ts_decay_linear 因为权重集中在新近数据，一旦近期数据出现缺失，对最终结果的影响比 ts_mean 更明显。

三、一个简单的区分方法

在选算子之前，先看字段的“日变化率”：

日变化率小（< 5%）
的字段：ts_mean 和 ts_decay_linear 差异不大，优先用 ts_mean（更稳定）

日变化率大（> 10%）
的字段：ts_decay_linear 可能比 ts_mean 更合理，但需要注意它可能放大近期噪声

事件稀疏型字段
：ts_decay_linear 有时比 ts_mean 更有效，但需要配合较长的窗口来稳定信号

四、可以复现的一个简单检查

如果想验证自己的因子是否受算子选择影响，可以在同一个模板里只改“平滑方式”这一个参数，对比两个版本的结果。如果差异在 0.2 个 Sharpe 以上，说明这个因子的表现对平滑方式敏感，后续需要仔细选择；如果差异很小，则说明平滑方式不是该因子的主要决定因素。
- [code_template] `ts_mean(x, 20)`
- [code_template] `ts_decay_linear(x, 20)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
