---
title: "残差剔因子后相关性没降或 Sharpe 骤跌？先区分 vector_neut 与 regression_neut"
type: forum_insight
permalink: memory/forum_insights/forum_45039535543831_-sharpe-vecto
item_id: 45039535543831
votes: 0
tags: [forum, low_sharpe, self_correlation]
---

# 残差剔因子后相关性没降或 Sharpe 骤跌？先区分 vector_neut 与 regression_neut

## Observations
- [summary] 用残差法剥离共同因子或压低相关性时，vector_neut(x, y) 和 regression_neut(x, y) 看似都在剔除 y 的方向，但前者不带截距，后者做含截距的当日横截面回归，未去均值时输出可能完全不同。

拿算子文档里三只股票的截面数值举例：x = [1, 2, 3]，y = [3, 4, 5]，满足 x = y − 2。vector_neut(x, y) 减去 y × (x·y)/(y·y) = y × (26/50)，输出 [-0.56, -0.08, 0.40]。它与 y 的点积确实为 0，但和 y 的横截面 Pearson 相关系数是 +1，后续一旦进 Market 中性化减均值或套外层 rank，排序与原信号 x 一模一样。而 regression_neut(x, y) 拟合 a = −2, b = 1，残差直接为 [0, 0, 0]，一眼就能看出 x 在线性上没有超出 y 的增量。

所以当 y 是借券费率、估值比率这类截面均值非零的变量时，未做中心化就直接 vector_neut(x, y)，部分投影系数会被均值偏移吃掉，未必剔干净线性共线性。实测对照时可以固定其余设置，在共同有效股票上同时跑三组：对 x、y 先横截面去均值再 vector_neut，直接 regression_neut(x, y)，以及单独查看拟合项 regression_proj(x, y) 的表现。前两组可核对平台缺失值与边界实现是否一致；对照残差项与拟合项的 Sharpe 和相关性，则能判断残差化掉分究竟是因为原预测力本来就集中在共同暴露 a + b·y 上，还是被外层 rank、截断或行业中性化重新改变了正交关系。

https://platform.worldquantbrain.com/learn/operators
- [code_template] `vector_neut(x, y) 和 regression_neut(x, y)`
- [code_template] `vector_neut(x, y) 减去 y × (x·y)/(y·y) = y × (26/50)`
- [code_template] `vector_neut(x, y)，部分投影系数会被均值偏移吃掉，未必剔干净线性共线性。实测对照时可以固定其余设置，在共同有效股票上同时跑三组：对 x、y 先横截面去均值再 vector_neut，直接 regression_neut(x, y)`
- [code_template] `regression_proj(x, y)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[LOW_SHARPE]]
