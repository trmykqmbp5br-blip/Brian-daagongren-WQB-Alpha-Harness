---
title: "快速了解operator：ts_scale"
type: forum_insight
permalink: memory/forum_insights/forum_39101209830551_-operator-ts_scale
item_id: 39101209830551
votes: 0
tags: [forum, general]
---

# 快速了解operator：ts_scale

## Observations
- [summary] 什麼是 ts_scale？

ts_scale 是一個時間序列標準化運算符，能夠將 Alpha 值標準化到可比較的範圍內。它在比較當前訊號與歷史資料時特別有用，是強化訊號和降低相關性的強大工具。

為什麼使用 ts_scale？

處理偏態資料：許多資料集都高度偏態，ts_scale 能有效處理這個問題

保持訊號強度：相比於 scale 或 rank 函數，ts_scale 較不會削弱訊號

標準化範圍：將不同尺度的資料統一到相同範圍內進行比較

語法說明

ts_scale(x, d, constant = 0)

參數解釋：

x：要標準化的變數（例如股價、交易量等）

d：考慮的過去天數

constant：加到結果上的常數（預設為 0）

計算公式

ts_scale(x, d, constant) = (x - ts_min(x, d)) / (ts_max(x, d) - ts_min(x, d)) + constant

其中：

ts_min(x, d)：過去 d 天內 x 的最小值

ts_max(x, d)：同期間的最大值

(x - min) / (max - min)：當前值相對於其近期歷史的相對位置

操作指南

選擇適當的回望天數（通常 3-30 天）

結合其他運算符使用以增強效果

注意市場環境變化對標準化效果的影響

總結

ts_scale 提供了一種優雅的方式來處理時間序列資料的標準化問題，是 Alpha 開發中的重要工具。
- [code_template] `ts_scale(x, d, constant = 0)`
- [code_template] `ts_scale(x, d, constant) = (x - ts_min(x, d)) / (ts_max(x, d) - ts_min(x, d))`
- [code_template] `ts_min(x, d)`
- [code_template] `ts_max(x, d)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
