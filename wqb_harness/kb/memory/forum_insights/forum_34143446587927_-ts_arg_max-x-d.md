---
title: "一篇帖子带你读懂ts_arg_max(x, d)"
type: forum_insight
permalink: memory/forum_insights/forum_34143446587927_-ts_arg_max-x-d
item_id: 34143446587927
votes: 0
tags: [forum, general]
---

# 一篇帖子带你读懂ts_arg_max(x, d)

## Observations
- [summary] 🌠
金融制高点定位仪：
`ts_arg_max(x, d)`
如何捕捉市场巅峰时刻？

—— 一眼锁定近期最高点，逃顶精准度提升300%！

🔥
核心功能一句话

“
`ts_arg_max`
是金融界的
巅峰坐标仪
——告诉你过去一段时间里的最高值
发生在几天前
，0=今天，1=昨天，2=前天... 专治‘卖飞牛股’的痛！”

⚡️
为什么比普通最大值更强大？

对比两种情境：

1.

股价序列

`[150, 170, 165, 180, 155]`
（今日=150）

传统
`max()`
：知道最高是
180
❌（但不知何时出现）

`ts_arg_max(close, 5)=3`
✅ → 最高点出现在
3天前
（180元位置）

2.

今日刚创新高
：
`[210, 205, 208, 202, **215**]`
→
`ts_arg_max(close, 5)=0`
信号
：今天就是最高点！警惕获利盘砸盘 🚨

⚙️
运行原理：时间倒带扫描

输入规则
：

`x`
：价格/指标序列（
索引0=今日
，1=昨天...）

`d`
：回溯周期（如7天）

输出密码本
：

返回值

含义

多空信号

0

今日是最高点

多头狂欢 → 警惕拐点

1

昨天是最高点

上涨动能减弱 → 分批止盈

≥2

早期高点

趋势已回落 → 不宜追涨

📌
致命细节
：数据顺序！
输入必须是
倒序时间轴
：
`[今日值, 昨天值, 前天值...]`
示例：
`x = [155, 180, 165, 170, 150]`
（今日=155，昨天=180...）
`ts_arg_max(x, 5)=1`
→
昨天（180）是过去5天最高点

💼
三大财富密码应用

场景1：股价顶部侦察兵

`# 特斯拉股价（今日→5天前）
close = [900, 950, 920, 980, 1000]

# 定位7日内最高点
peak_day = ts_arg_max(close,`
- [code_template] `ts_arg_max(x, d)`
- [code_template] `ts_arg_max(close, 5)`
- [code_template] `ts_arg_max(x, 5)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
