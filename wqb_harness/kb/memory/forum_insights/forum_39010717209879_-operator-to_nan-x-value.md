---
title: "快速了解 operator：to_nan(x, value = 0, reverse = false)"
type: forum_insight
permalink: memory/forum_insights/forum_39010717209879_-operator-to_nan-x-value
item_id: 39010717209879
votes: 0
tags: [forum, general]
---

# 快速了解 operator：to_nan(x, value = 0, reverse = false)

## Observations
- [summary] 什麼是 to_nan？

to_nan(x, value = 0, reverse = false) 是 Fast Expression 裡用來做資料清理的重要運算子。

它能把指定值轉成 NaN，讓後續統計運算忽略這些不希望參與計算的資料點。

核心邏輯：

- 預設 reverse = false：把等於 value 的值轉成 NaN

- 當 reverse = true：只保留等於 value 的值，其餘都轉成 NaN

為什麼需要 to_nan？

量化特徵常會出現「技術上存在，但經濟意義很弱」的值，例如：

- volume = 0：通常代表無交易，容易扭曲平均與排序

- price = 0：可能是資料錯誤或占位符

若直接把這些值丟進 mean()、rank()、zscore()，很容易造成偏差。

to_nan 可以明確定義過濾規則，提升訊號可靠性。

語法說明

to_nan(x, value = 0, reverse = false)

參數解釋：

- x：原始資料序列

- value：要匹配的目標值（預設 0）

- reverse：是否反向保留邏輯（預設 false）

實務範例

to_nan(volume, value = 0)

拆解如下：

- 先掃描 volume 序列

- 將所有 0 成交量改成 NaN

- 其餘有效成交量保留

效果：

- 後續統計運算會更聚焦在有交易意義的觀測值

- 可避免無交易資料污染特徵分布

操作建議

- 先確認哪些值屬於「無效值」再設定 value

- 若要研究異常樣本，可切換 reverse = true 只保留特例

- to_nan 後再接 rank() 或 zscore()，通常更穩定

- 建議觀察轉換前後的缺失率與分布變化

總結

to_nan 提供了精細且可控的資料過濾機制。

透過明確處理無效值與特例，你可以讓 Alpha 特徵更乾淨、更穩健，降低雜訊對模型的干擾。
- [code_template] `rank()、zscore()`
- [code_template] `rank() 或 zscore()`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
