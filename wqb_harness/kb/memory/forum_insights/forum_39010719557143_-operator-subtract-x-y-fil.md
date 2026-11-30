---
title: "快速了解 operator：subtract(x, y, filter = false)"
type: forum_insight
permalink: memory/forum_insights/forum_39010719557143_-operator-subtract-x-y-fil
item_id: 39010719557143
votes: 0
tags: [forum, general]
---

# 快速了解 operator：subtract(x, y, filter = false)

## Observations
- [summary] 什麼是 subtract？

subtract(x, y, filter = false) 是 Fast Expression 中最基礎、也最常用的差值運算子之一。

它直接計算兩個序列的差值 x - y，不只反映差距大小，也保留方向資訊。

和 abs(x - y) 的差別在於：

- subtract(x, y) 會保留正負號（方向）

- abs(x - y) 只看距離大小，不看方向

為什麼需要 subtract？

在 Alpha 設計中，方向常常比單純幅度更重要：

- x > y：代表相對偏強

- x < y：代表相對偏弱

這種方向差值在動能、均值回歸、相對強弱策略中都非常實用。

另外，filter = false（預設）時，不會主動移除 NaN，能保留原始時間序列對齊，

這對多個特徵一起運算時非常關鍵。

語法說明

subtract(x, y, filter = false)

參數解釋：

- x：被減數序列

- y：減數序列

- filter：是否對缺失值做過濾（預設 false）

實務範例

subtract(close, mean(close, 10))

拆解如下：

- mean(close, 10)：計算 10 期均價

- subtract(close, mean(close, 10))：計算現價相對均價的偏離

效果：

- 正值：價格高於均線（偏強）

- 負值：價格低於均線（偏弱）

- 常可作為超買/超賣或均值回歸訊號輸入

操作建議

- 建議搭配 rank()，做橫截面標準化

- 建議搭配 zscore()，做時序波動尺度校正

- 若只需方向可再接 sign()

- 維持 filter 參數一致，避免特徵間時間對齊錯位

總結

subtract 是建構偏離型 Alpha 的核心積木。

它同時提供「幅度 + 方向」資訊，且能和 rank()、zscore()、sign() 靈活組合，是非常高頻使用的基礎 operator。
- [code_template] `rank()、zscore()、sign()`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
