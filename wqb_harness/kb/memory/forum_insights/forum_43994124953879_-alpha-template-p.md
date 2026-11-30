---
title: "[Alpha Template] 长窗新闻评分 × 短期价格：Python实现（USA/D1换手15–30%主题，综合加成5.51，单Alpha9.4刀）"
type: forum_insight
permalink: memory/forum_insights/forum_43994124953879_-alpha-template-p
item_id: 43994124953879
votes: 0
tags: [forum, high_turnover, low_fitness, low_sharpe, concentrated_weight]
---

# [Alpha Template] 长窗新闻评分 × 短期价格：Python实现（USA/D1换手15–30%主题，综合加成5.51，单Alpha9.4刀）

## Observations
- [summary] 分享一个USA/D1换手15–30%主题的Python Alpha研究案例：

**长窗非负新闻评分乘积 × 短期价格rank → 相对市值分桶去均值 → 非极端波动时更新，否则保持旧信号。**

**最直接的扩展：固定结构与设置，替换名称含sentiment、取值非负且尺度相近的数据字段，有望找到更多Alpha候选。**本轮84个预筛选替换字段中，83个IS Sharpe≥1，63个Training与Test Sharpe均≥1；但高相关变体、提交检查和主题匹配仍需筛选。

## 从母式A到提交版G：每一步为什么改

研究版本以A–G代称。母式为：

`-ts_product(maximum_positive_sentiment_score_5, 600)`

A：IS Sharpe1.10、Fitness1.58、回撤36.29%、换手16.81%、PC0.6275、约束Sharpe0.32。主要问题是Sharpe偏低、回撤大、约束表现弱。

**换字段：**批量筛选后选出B，保留连乘结构，更换新闻评分。后续提升包含字段变化，不能全部归为母式调参。

**加价格项：**对B做88组设置、窗口和算子回测。单改设置或窗口未同时满足Sharpe、Cluster和目标换手；价格交互版C三项PASS。但窗口与Decay也有变化，不能把提升单独归因于价格rank。

**加分组与门控：**C仍有集中度警告和较大回撤。分组整理市值暴露，门控在异常波动时暂停更新。继续比较分组、窗口、Decay和Truncation后选出F，以部分收益换取风险改善。

**转Python：**复刻F并检查成员时点，得到提交版G。两版日收益相关约0.938，未完全等价；G普通指标略升，但回撤增大、约束Sharpe下降、Cluster出现WARNING。

研究顺序：**筛选底座 → 价格交互 → 风险整理 → 核验Python实现。**

## 信号实例：最终提交的Python版本

**G（PYTHON，ACTIVE / OS）**于北京时间2026年10月3日20:49提交。当日仅提交这一条，取得 **9.40美元Base Pay**。

**提交时账户背景：Value Factor（VF）= 0.71；Daily Osmosis Rank（Daily OS）= 0.78。**

以下为该提交版的历史指标：

| IS Sharpe | Fitness |   换手 | 最大回撤 |         PC / SC |
| --------: | ------: | -----: | -------: | --------------: |
|      1.71 |    2.04 | 16.45% |   15.42% | 0.5408 / 0.2619 |

Training Sharpe1.58、约束Sharpe1.18、Cluster1.50 WARNING。

**5.51为提交版历史快照的综合主题倍率，目标换手主题单项为3**；后续综合倍率变为4.89。倍率不能反推付款，复现也不保证相同Base Pay。

下图为较早Python版的主题提示（Sharpe1.69、换手16.51%），最终提交指标以上表为准。

提交设置：USA / TOP3000 / D1；Decay12；SUBINDUSTRY；Truncation0.08；PYTHON
- [code_template] `ts_product(maximum_positive_sentiment_score_5, 600)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
