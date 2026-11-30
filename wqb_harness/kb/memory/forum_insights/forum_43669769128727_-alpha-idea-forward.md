---
title: "【Alpha Idea】预期市盈率的'冷门价值'：Forward PE 单字段低频骨架在 JPN 市场的因子化尝试"
type: forum_insight
permalink: memory/forum_insights/forum_43669769128727_-alpha-idea-forward
item_id: 43669769128727
votes: 0
tags: [forum, high_turnover, concentrated_weight, self_correlation, low_margin]
---

# 【Alpha Idea】预期市盈率的"冷门价值"：Forward PE 单字段低频骨架在 JPN 市场的因子化尝试

## Observations
- [summary] TL;DR
：在几乎全员卷量价与情绪的 JPN 市场，用一个人人可查却少人问津的估值字段——fundamental30 的 Price to Forecasted Earnings（userCount 仅 10）——构建了单假设、单路径的低频价值骨架。两个变体均已通过平台 IS 测试并提交：S 2.10 / F 1.86 / Margin 27bp / TO 7.2%，以及 S 2.04 / F 1.68 / Margin 31bp / TO 5.5%。本文按征文要求拆解 idea、数据处理、实现、模板与踩坑。

💡 一、核心 Idea

灵感来源
：一次对 JPN 数据集的"冷门度扫描"。在按 userCount / alphaCount 排序 Fundamental 类字段时，发现 fundamental30（Japan fundamental data by sectors）里躺着一个
`fnd30_679cr`
（Price to Forecasted Earnings，预期市盈率），覆盖 JPN TOP1600 一半的股票，但 userCount 只有 10、alphaCount 只有 17——在 JPN 这个反转与动量严重内卷的市场，前瞻估值口径几乎无人问津。

经济逻辑
：预期市盈率 = 价格 ÷ 预测 EPS。相比静态 trailing PE，forward 口径的"便宜"是相对未来盈利的便宜：当预测盈利下修时，PE 分母自动变大，"盈利塌方前的假便宜"会被信号部分自动剔除。低 forward PE 组合长期跑赢高 forward PE 组合，是价值效应在前瞻口径下的表达；而日本市场低估值、高股息的纪律文化，是价值因子历史上最稳定的市场之一。

为什么可能带来超额收益
：①JPN 估值效应有长期历史支撑；②forward 口径相对静态 PE 降低了价值陷阱噪声；③字段拥挤度极低（userCount=10），从源头上远离高度内卷的信号空间，相关性检查天然友好。

设计纪律
：整条表达式只表达"便宜 vs 昂贵"这一个经济假设，单信号主干、单依赖路径，不做多主干拼接。

📊 二、数据处理

数据集：fundamental30（Japan fundamental data by sectors，Fundamental 类）；字段：
`fnd30_679cr`
（Price to Forecasted Earnings，VECTOR 类型，覆盖率约 50%）。

vec_avg 聚合
：字段是 VECTOR（每股多条预测记录），用
`vec_avg`
压成每股单值，避免后续时序算子对向量的语义歧义。

ts_backfill(x, 132)
：覆盖率只有 50%，不回填会丢掉一半样本、信号时断时续。132 个交易日约两个季度，让"最新报告期暂无覆盖"的股票继续持有上一期预期值。这里刻意呼应论坛近期"无脑 ts_backfill 不可取"的讨论：低频估值字段更新慢、陈旧风险可控，恰恰是 backfill 的适用场景；量价类字段请勿照抄这个窗口。

不做 winsorize
：尾部交给 group_zscore 的标准化与 truncation 0.08 处理，实测 CW PASS，链路保持最短。

⚙️ 三、实现方式

变体 A（industry 分组）：

`hump(group_zscore(-ts_backfill(vec_avg(fnd30_679cr),132),industry),hump=0.0005)`

逐层拆解：取负号（低 PE 做多、高 PE 做空）→ group_zscore 行业内标准化（"便宜"必须和同行业比，跨行业 PE 中枢不可比）→ hump 滤掉小幅变动压换手。

Setting 面板与理由
（JPN / TOP1600 / D1）：

decay=5：低频基本面信
- [code_template] `ts_backfill(x, 132)`
- [code_template] `hump(group_zscore(-ts_backfill(vec_avg(fnd30_679cr),132),industry),hump=0.0005)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
