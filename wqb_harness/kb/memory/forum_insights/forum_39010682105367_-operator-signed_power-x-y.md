---
title: "快速了解 operator：signed_power(x, y)"
type: forum_insight
permalink: memory/forum_insights/forum_39010682105367_-operator-signed_power-x-y
item_id: 39010682105367
votes: 0
tags: [forum, general]
---

# 快速了解 operator：signed_power(x, y)

## Observations
- [summary] 什麼是 signed_power？

signed_power(x, y)（有些語法寫作 signPower(x, y)）是一個保留方向的次方運算子。
它的核心是：保留 x 的正負號，並用指數 y 調整數值幅度。

數學形式：

signed_power(x, y) = sign(x) × |x|^y

這代表結果會維持原始方向（正或負），同時改變強弱程度。

為什麼需要 signed_power？

在量化研究裡，我們常希望：

- 放大強訊號（不論正向或負向）
- 保留方向資訊（不要破壞正負號）
- 視需求壓縮或強化尾部極端值

signed_power 正好能做到這些目標。

參數直覺：

- 當 y > 1：放大訊號（大值更突出）
- 當 0 < y < 1：柔化訊號（極端值被壓縮）

語法說明

signed_power(x, y)

參數解釋：

- x：原始訊號（可正可負）
- y：次方參數（控制放大或壓縮程度）

實務範例

signed_power(zscore(delta(close, 1)), 3)

拆解如下：

- delta(close, 1)：計算一期價格變化
- zscore(...)：把變化標準化到可比較尺度
- signed_power(..., 3)：保留方向並放大強訊號

效果：

- 強勢上漲的訊號被明顯放大
- 強勢下跌的訊號也保留方向並增強強度
- 在動能與均值回歸策略中，常能提升訊號辨識度

操作建議

- 建議搭配 rank() 或 zscore() 使用，先做尺度統一
- y = 2~4 常用於強化訊號
- y = 0.5~0.8 常用於抑制極端值
- 參數需回測驗證，避免過度放大導致不穩定

總結

signed_power 是一個兼具方向保留與幅度調控能力的實用 operator。
它能在「強化訊號」與「穩健性」之間取得平衡，是 Alpha 特徵工程中非常值得常用的工具。
- [code_template] `signed_power(x, y)`
- [code_template] `signed_power(x, y)（有些語法寫作 signPower(x, y)`
- [code_template] `signed_power(x, y) = sign(x)`
- [code_template] `signed_power(zscore(delta(close, 1)), 3)`
- [code_template] `zscore(...)`
- [code_template] `signed_power(..., 3)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
