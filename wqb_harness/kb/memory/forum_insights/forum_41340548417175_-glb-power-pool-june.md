---
title: "【GLB Power Pool】June主题批量回测 — 数据集筛选与区域 Sharpe 踩坑"
type: forum_insight
permalink: memory/forum_insights/forum_41340548417175_-glb-power-pool-june
item_id: 41340548417175
votes: 0
tags: [forum, high_turnover, low_sharpe, low_2y_sharpe, concentrated_weight]
---

# 【GLB Power Pool】June主题批量回测 — 数据集筛选与区域 Sharpe 踩坑

## Observations
- [summary] 最近在做
GLB/D1 Dataset Power Pool June`26
主题，分享几条批量跑模拟时的实操经验，供还在赶 6 月 28 日截止的朋友参考。

1. 先确认主题数据集范围

Data 页勾选 Theme 后，我用 API 拉
`region=GLB, delay=1, theme=true`
的数据集列表，当前大约
59 个
dataset。不要凭记忆手搓字段，未进 Theme 列表的字段即使能回测，
`MATCHES_THEMES`
也可能对不上。

2. Universe 建议多试，不要只盯 TOP3000

GLB 我这边会轮换
`TOPDIV3000`
、
`TOP3000`
、
`MINVOL1M`
。例如
`le0PgoM5`
（
`pv13`
相关字段，
`group_rank(..., country)`
）在
`TOPDIV3000 + COUNTRY`
下 IS Sharpe
0.99
，2Y Sharpe
1.57
（离 1.58 差一点点），但 EMEA 区域 Sharpe 只有
0.02
，三项区域检查里 EMEA 直接 FAIL。

这说明 GLB 不能只看总 Sharpe，
`LOW_GLB_AMER / EMEA / APAC_SHARPE`
经常比总 Sharpe 更早卡人。

3. Neutralization 优先 COUNTRY / SLOW_AND_FAST

analyst、fundamental 类 dataset 我优先试
`COUNTRY`
和
`SLOW_AND_FAST`
；earnings 类有时
`SUBINDUSTRY`
也能出信号，但要看具体字段覆盖率。model 类（如
`mdl238`
）
`SECTOR`
中性化有时 turnover 会飙得很高，要配合 decay 和 truncation 一起看。

4. 提交前必看 MATCHES_THEMES

平台 checks 里会出现
`MATCHES_THEMES`
，主题名应为
GLB/D1 Dataset Power Pool June`26
。我这边有些 alpha 同时命中
`GLB High Turnover Theme`
，注意别和另一个高换手主题搞混设置。

5. 批量节奏

主题 dataset 多、单 dataset 字段也多，建议：

按 dataset 大类分批（analyst / fundamental / model / pv …），每批控制并发，避免 simulation 队列堵死；

每轮结束留间隔再发下一批（我本地脚本默认几分钟级 gap）；

先筛
`MATCHES_THEMES + 区域 Sharpe`
，再花时间做二阶，避免在无效底子上浪费 slot。

大家 GLB 主题这边有什么好用的 dataset 组合或中性化套路？尤其是 EMEA 区域 Sharpe 比较难的情况，欢迎交流。
- [code_template] `group_rank(..., country)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
