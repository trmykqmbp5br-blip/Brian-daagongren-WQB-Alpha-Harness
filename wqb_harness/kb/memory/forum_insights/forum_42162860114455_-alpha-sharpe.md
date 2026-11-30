---
title: "【状态依赖】同一个 alpha 在牛/熊/震荡的 sharpe 能差 1.0，全样本平均把它掩盖了（USA/TOP3000/D1）"
type: forum_insight
permalink: memory/forum_insights/forum_42162860114455_-alpha-sharpe
item_id: 42162860114455
votes: 0
tags: [forum, low_sharpe]
---

# 【状态依赖】同一个 alpha 在牛/熊/震荡的 sharpe 能差 1.0，全样本平均把它掩盖了（USA/TOP3000/D1）

## Observations
- [summary] 我有个 alpha 全样本 sharpe 1.3，挺高兴，结果有天手贱按市场状态拆开看，脸都绿了：牛市那段 2.1、震荡 1.0、熊市 -0.1。也就是说它
只在牛市赚钱，熊市是亏的
，全样本平均刚好把亏损盖住了。

根因：
很多动量/低波类信号天生挑市场状态——低波在熊市爽、动能在牛市爽。你用
`ts_zscore(market_return, 60)`
或者干脆拉一个大盘 200 日斜率当 regime 标签，把回测切成牛/熊/震荡三段各自报 sharpe。如果有一段是负的，别急着上，先想清楚"我这个 alpha 到底赚的是哪种状态的钱"。

我的筛法：
后来筛 alpha 必看这个——三段都正才敢说是"全天候"，有一段塌的就当"状态依赖型"单独管（降仓位 or 只在大盘斜率>0 时开）。实测一个低波 alpha 全样本 sharpe 1.2，拆完发现熊市段 -0.3，加了个"大盘 60 日斜率>0 才持有"的门控，熊市段从 -0.3 拉到 0.4，全样本反而更稳了。你们有没有拆完发现"原来只在一种市场里赚钱"的？祝大家 vf 早日 1.0。
- [code_template] `ts_zscore(market_return, 60)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[LOW_SHARPE]]
