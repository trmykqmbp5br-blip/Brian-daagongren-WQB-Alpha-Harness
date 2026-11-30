---
title: "改用sqlite去跑super alpha"
type: forum_insight
permalink: memory/forum_insights/forum_35668741994135_-sqlite-super-alpha
item_id: 35668741994135
votes: 0
tags: [forum, high_turnover, self_correlation]
---

# 改用sqlite去跑super alpha

## Observations
- [summary] 也是论坛看到的帖子，原帖用的mysql可能还需要安装之类比较复杂，改用sqlite装上库就能直接跑了

`# insert_sa.py import sqlite3 import random import json # SQLite 数据库文件路径 SQLITE_DB_PATH = 'world_quant.db' selections = { "POSITIVE": [ '1', 'own* (1-self_correlation)', 'own* (1-prod_correlation)', 'own* (1-turnover)', 'own* (1-self_correlation*turnover)', 'own* (1-prod_correlation*turnover)', 'own* (1-prod_correlation*turnover*self_correlation)', 'own* (1-self_correlation)*(1-turnover)', 'own* (1-prod_correlation)*(1-turnover)', 'own* (1-prod_correlation)*(1-self_correlation)', 'own* (1-prod_correlation)*(1-turnover)*(1-self_correlation)', 'own* (1-self_correlation)*turnover', 'own* (1-prod_correlation)*turnover', '\r\nx = if_else(category == "PRICE_MOMENTUM", 2, 1); y = if_else(category == "PRICE_REVERSION", 0.5, 1); z = (long_count * x * y - short_count); if_else(turnover > 0.2, nan, z)', '!in(datacategories, "pv")', '!in(datacategories, "pv") && !in(datacategories, "analyst")', '(!in(datacategories, "pv") && os_start_date > "2012-06-01" && color!="PURPLE") * 1/turnover', '(!in(datacategories, "pv") && os_start_date > "2012-06-01" && color!="PURPLE") * turnover', '(in(datacategories, "option") || in(datacategories, "model")) && (os_start_date > "2012-06-01" && color!="PURPLE") * turnover', &nb`
- [code_template] `if_else(category == "PRICE_MOMENTUM", 2, 1)`
- [code_template] `if_else(category == "PRICE_REVERSION", 0.5, 1)`
- [code_template] `if_else(turnover > 0.2, nan, z)', '!in(datacategories, "pv")', '!in(datacategories, "pv") && !in(datacategories, "analyst")`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
