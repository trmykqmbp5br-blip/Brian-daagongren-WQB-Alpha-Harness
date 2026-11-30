---
title: "【Data】怎么用 earnings 的日历、惊喜和确认日字段"
type: forum_insight
permalink: memory/forum_insights/forum_43568407275287_-data-earnings
item_id: 43568407275287
votes: 0
tags: [forum, general]
---

# 【Data】怎么用 earnings 的日历、惊喜和确认日字段

## Observations
- [summary] Data Explorer 里 earnings1、earnings3、earnings4 都叫 earnings，但不是同一种东西。官方帖
Getting started with Earnings Datasets
已经讲了 PEAD 和 backfill。这篇不重复入门，只补三件事：哪些表已经被写烂、哪些字段几乎没人动、按财报公告日该怎么接。数字是 2026-09-18、USA TOP3000 / D1。

数据集

格子里实际是什么

USA TOP3000 D1 Alpha

建议

earnings4

期权怎么给财报日定价（IV、跨式）

13292

入门读官方帖，提交别再扫

earnings3

距下次 / 上次公告还有几天

6971

只进 trade_when，不要 rank

earnings6

国际公司事件日历

4822

USA 上已经挤

earnings2

财务事件日历

2388

同样是日历，不是惊喜

earnings27

分析师邮件情绪，覆盖 0.27

1504

覆盖太稀，当主信号不稳

earnings14

即将披露、实际、量价反应

418

EAR / 量比还冷，EPS 绝对值已挤

earnings1

实际 EPS/营收 vs 共识

257

自己算 (实际−共识)/|共识|

earnings9

确认披露日比往年早还是晚

62

优先 pit 版 zscore

这篇要解决的问题

财报字段不是日频基本面。EPS 一季才变一次，拿 ts_mean(EPS, 252) 等于把台阶抹平。距下次公告还有几天，也没有「越大越好」的经济学——拿去 rank，就是在交易谁更晚发财报。真正能当截面信号的，主要是三类：惊喜（实际减共识）、确认日比往年早还是晚、公告后几天的量价反应。

VECTOR 类型先 vec_avg 压成一个数，再进 rank / group_zscore。日历字段只放进 trade_when。

公告前后

用哪张表

字段干什么

USA Alpha 大概多少

公告前约 30 天

确认日有没有推迟

管理层比往年更早还是更晚敲定「哪天发财报」。偏晚往往不是好消息。

earnings9 全表只有 62 条 Alpha

公告前 5 天

日历只开窗，不当信号

只在即将披露的几天里交易。距下次公告还有几天，本身不是越大越好。

ern3_next_interval 已经 2701 条

公告当天

自己算惊喜，不要排 EPS 绝对值

实际减去共识，再除以共识的绝对值。EPS 大的公司不是惊喜更大。

earnings1 全表 257 条；ern14_wshactualeps 227 条

公告后 1～20 天

短窗拿着惊喜，用反应过滤

PEAD 是公告
- [code_template] `ts_mean(EPS, 252)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
