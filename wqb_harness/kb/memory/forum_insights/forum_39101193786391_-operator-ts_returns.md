---
title: "快速了解operator：ts_returns"
type: forum_insight
permalink: memory/forum_insights/forum_39101193786391_-operator-ts_returns
item_id: 39101193786391
votes: 0
tags: [forum, general]
---

# 快速了解operator：ts_returns

## Observations
- [summary] 什麼是 ts_returns？

ts_returns 運算符用於計算時間序列在滾動視窗內的報酬率。它衡量某個數值相對於其過去數值（延遲 d 步）的相對變化，是衡量動量和績效趨勢的核心工具。

為什麼使用ts_returns？

動量捕捉：有效識別股票的短期和長期動量

績效衡量：量化資產在不同時間框架下的表現

趨勢分析：理解價格變化的方向和幅度

語法說明與計算模式

ts_returns 可以用兩種模式定義：

模式 1 — 簡單報酬率

ts_returns(x, d, mode = 1) = (x – ts_delay(x, d)) / ts_delay(x, d)

這計算相對於延遲值的百分比變化。

模式 2 — 對稱報酬率

ts_returns(x, d, mode = 2) = (x – ts_delay(x, d)) / ((x + ts_delay(x, d))/2)

操作指南

根據策略需求選擇適當的時間窗口

考慮使用對稱報酬率以減少極值影響

結合其他技術指標進行訊號確認

總結

ts_returns 是量化分析中不可或缺的工具，為動量策略和趨勢分析提供堅實基礎。

---------------------------------------------------------------------------------------------------------------------------

以上是我個人對於operator的淺見，如果有任何地方有誤不妨在文章下留言讓我知道。
- [code_template] `ts_returns(x, d, mode = 1) = (x – ts_delay(x, d)) / ts_delay(x, d)`
- [code_template] `ts_returns(x, d, mode = 2) = (x – ts_delay(x, d)) / ((x + ts_delay(x, d))/2)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
