---
title: "請問alpha介面中的程式碼與stimulate的結果的關係"
type: forum_insight
permalink: memory/forum_insights/forum_13045420787607_-alpha-stimulate
item_id: 13045420787607
votes: 0
tags: [forum, general]
---

# 請問alpha介面中的程式碼與stimulate的結果的關係

## Observations
- [summary] 我之前對於量化金融領域一無所知，但最近想多多嘗試與學習。

但我對於官方給出的example就不太理解了

rank(-ts_delta(close,2))

這行程式碼的意思 應該是 排序 近兩天股票的漲跌幅的負數。但沒有仔細說明要針對排序後的股票執行怎麼樣的操作對吧?

(比方說 第一名就買10張，持有一天後賣出)

那為甚麼我仍然可以直接輸出這個alpha的回測結果呢?

還是其實有所謂的系統預設? 預設針對排名出來的股票買多少、持有多久?

如果有的話，請問在哪裡可以閱讀與設定呢?

目前看了官方給的資料還研究不太出來，希望有人能提點一下

感謝
- [code_template] `rank(-ts_delta(close,2))`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
