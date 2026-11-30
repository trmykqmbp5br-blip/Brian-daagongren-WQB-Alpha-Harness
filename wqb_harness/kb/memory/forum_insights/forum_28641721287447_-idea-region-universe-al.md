---
title: "因子日历：根据idea全region、全universe遍历alpha"
type: forum_insight
permalink: memory/forum_insights/forum_28641721287447_-idea-region-universe-al
item_id: 28641721287447
votes: 0
tags: [forum, general]
---

# 因子日历：根据idea全region、全universe遍历alpha

## Observations
- [summary] 1、找到想要进行挖掘的idea，并通过fast expression表示出来

`alpha_template = 'N={day};DMZ=if_else(HIGH+LOW<=ts_delay(HIGH,1)+ts_delay(LOW,1),0,MAX(ABS(HIGH-ts_delay(HIGH,1)),ABS(LOW-ts_delay(LOW,1))));DMF =if_else(HIGH+LOW>ts_delay(HIGH,1)+ts_delay(LOW,1),0,MAX(ABS(HIGH-ts_delay(HIGH,1)),ABS(LOW-ts_delay(LOW,1))));DIZ=if_else((ts_sum(DMZ,N)+ts_sum(DMF,N))==0,0,ts_sum(DMZ,N)/(ts_sum(DMZ,N)+ts_sum(DMF,N))*100);DIF=if_else((ts_sum(DMZ,N)+ts_sum(DMF,N))==0,0,ts_sum(DMF,N)/(ts_sum(DMZ,N)+ts_sum(DMF,N))*100);DDI= DIZ-DIF;-DDI`

2、设置回测settings必备参数

`universes = { 'USA': ['TOP3000', 'TOP1000', 'TOP500', 'TOP200', 'ILLIQUID_MINVOL1M', 'TOPSP500'], 'GLB': ['TOP3000', 'MINVOL1M'], 'EUR': ['TOP1200', 'TOP800', 'TOP400', 'ILLIQUID_MINVOL1M'], 'ASI': ['MINVOL1M', 'ILLIQUID_MINVOL1M'], 'CHN': ['TOP2000U'], 'KOR': ['TOP600'], 'TWN': ['TOP500', 'TOP100'], 'HKG': ['TOP800', 'TOP500'], 'JPN': ['TOP1600', 'TOP1200'], 'AMR': ['TOP600'] } neutralizations = { 'USA': ['NONE', 'CROWDING', 'FAST', 'SLOW', 'MARKET', 'SECTOR', 'INDUSTRY', 'SUBINDUSTRY', 'SLOW_AND_FAST'], 'GLB': ['NONE', 'CROWDING', 'FAST', 'SLOW', 'MARKET', 'SECTOR', 'INDUSTRY', 'SUBINDUSTRY', 'COUNTRY', 'SLOW_AND_FAST'], 'EUR': ['NONE', 'CROWDING', 'FAST', 'SLOW', 'MARKET', 'SECTOR', 'INDUSTRY', 'SUBINDUSTRY', 'COUNTRY', 'SLOW_AND_FAST'], 'ASI': ['NONE', 'CROWDING', 'FAST', 'SLOW', 'MARKET', 'SECTOR', 'INDUSTRY', 'SUBINDUSTRY', 'COUNTRY', 'SLOW_AND_FAST'], 'CHN': ['NONE', 'CROWDING', 'FAST', 'SLOW', 'MARKET', 'SECTOR', 'INDUSTRY', 'SUBINDUSTRY', 'SLOW_AND_FAST'], 'KOR': ['NONE', 'MARKET', 'SECTOR', 'INDUSTRY', 'SUBINDUSTRY'], 'TWN': ['NONE', 'MARKET', 'SECTOR', 'INDUSTRY', 'SUBINDUSTRY'], 'HKG': ['NONE', 'MARKET', 'SECTOR', 'INDUSTRY', 'SUBINDUSTRY'], 'JPN': ['NONE', 'MARKET',`
- [code_template] `if_else(HIGH+LOW<=ts_delay(HIGH,1)+ts_delay(LOW,1),0,MAX(ABS(HIGH-ts_delay(HIGH,1)),ABS(LOW-ts_delay(LOW,1))))`
- [code_template] `if_else(HIGH+LOW>ts_delay(HIGH,1)+ts_delay(LOW,1),0,MAX(ABS(HIGH-ts_delay(HIGH,1)),ABS(LOW-ts_delay(LOW,1))))`
- [code_template] `if_else((ts_sum(DMZ,N)+ts_sum(DMF,N))==0,0,ts_sum(DMZ,N)/(ts_sum(DMZ,N)+ts_sum(DMF,N))*100)`
- [code_template] `if_else((ts_sum(DMZ,N)+ts_sum(DMF,N))==0,0,ts_sum(DMF,N)/(ts_sum(DMZ,N)+ts_sum(DMF,N))*100)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
