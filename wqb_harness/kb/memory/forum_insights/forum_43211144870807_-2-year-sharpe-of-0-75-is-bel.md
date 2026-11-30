---
title: "看到 '2 year Sharpe of 0.75 is below cutoff of 1.58'，先别急着调 decay"
type: forum_insight
permalink: memory/forum_insights/forum_43211144870807_-2-year-sharpe-of-0-75-is-bel
item_id: 43211144870807
votes: 0
tags: [forum, high_turnover, low_fitness, low_sharpe, low_2y_sharpe, concentrated_weight]
---

# 看到 "2 year Sharpe of 0.75 is below cutoff of 1.58"，先别急着调 decay

## Observations
- [summary] 这个报错出现的频率很高。常见的第一个反应是"还差 0.8，调调参就上去了"，然后开始无脑试 decay、truncation，甚至偷偷缩短回测窗口。结果要么永远差一口气，要么好不容易过了提交，OS 直接露馅。

这条报错信息量其实不小：它说的是
最近两年的 Sharpe 不行
，不是整个因子都废了。0.75 离 1.58 这么远，基本等于近两年没有稳定信号，靠微调参数补不上这个缺口。建议按下面顺序排查，比瞎调参有用：

先看 yearly Sharpe / 分年 PnL，定位是哪一年拖后腿。若集中在风格切换剧烈的年份，多半是暴露在没被中性化的行业/风格上。可以上 sector/subindustry 中性化，或把 rank() 换成 group_rank(, sector)——财务类字段在行业内才有可比性。

警惕信号"断粮"。delay1 财报字段更新慢，因子近两年容易后劲不足。可加 ts_backfill，或改用 quantile(ts_rank(x, N)) 这类时序排名，把更新节奏磨平。

别单吊一个数据源。纯基本面因子近两年集体失灵很常见，试着乘一个动量/波动类的价格因子，让信号带点"新鲜成分"，而不是全靠慢数据。

顺手看下 turnover。换手高的因子近两年经常被手续费吃掉，这时加 decay 是合理的——但理由是控换手，不是"调参"。

最后提醒：从大量 IS alpha 的检查统计看，Sharpe 和 2 year Sharpe 经常
一起 FAIL
，很少只挂一个。碰到这个报错别头疼医头，把整体 Sharpe、returns、fitness 一起过一遍。官方 How to improve Sharpe 也说得很直白：达标之后重点应放在收益上，别沉迷于把数字再凑高 0.1。
- [code_template] `rank() 换成 group_rank(, sector)`
- [code_template] `quantile(ts_rank(x, N))`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
