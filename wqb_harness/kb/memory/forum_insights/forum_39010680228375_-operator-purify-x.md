---
title: "快速了解 operator：purify(x)"
type: forum_insight
permalink: memory/forum_insights/forum_39010680228375_-operator-purify-x
item_id: 39010680228375
votes: 0
tags: [forum, general]
---

# 快速了解 operator：purify(x)

## Observations
- [summary] 什麼是 purify？

purify(x) 是 Fast Expression 中用於進階資料清理的運算子。

它的目標是降低雜訊與異常值影響，讓訊號更平滑、更適合後續建模。

和一般硬閾值過濾不同，purify 更像是自動化的分布修正器。

為什麼需要 purify？

在 Alpha 研究中，極端值常會放大統計偏差，造成：

- 排序結果被少數異常樣本主導

- 線性衰減或平滑運算不穩定

- 回測績效對單點行情過度敏感

purify 的價值在於：

- 根據資料分布自動辨識異常值

- 降低人工調參負擔

- 提升訊號一致性與穩健度

語法說明

purify(x)

參數解釋：

- x：待清理的資料序列

實務範例

purify(zscore(log_diff(close)))

拆解如下：

- log_diff(close)：計算價格對數變化

- zscore(...)：先把訊號做標準化

- purify(...)：再依實際分布抑制異常值與雜訊

效果：

- 訊號序列更平滑

- 極端行情對特徵的扭曲降低

- 更適合接續 rank()、decay_linear() 等運算

操作建議

- 建議先做標準化（如 zscore）再 purify

- 若資料品質偏差大，可先搭配 to_nan 清掉明顯無效值

- 檢查 purify 前後分布（偏度、峰度、尾部）

- 觀察是否改善 out-of-sample 穩定性，而非只看樣本內績效

總結

purify 是提升 Alpha 訊號品質的關鍵清理工具。

透過自動化異常值處理，它能讓特徵更穩定、對噪音更不敏感，是系統化研究流程中很實用的一步。
- [code_template] `zscore(log_diff(close)))`
- [code_template] `zscore(...)`
- [code_template] `rank()、decay_linear()`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
