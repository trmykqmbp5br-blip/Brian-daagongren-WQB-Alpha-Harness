---
title: "【Alpha灵感】MEA地区靠SUE模板点亮了Fnd"
type: forum_insight
permalink: memory/forum_insights/forum_41162316064023_-alpha-mea-sue-fnd
item_id: 41162316064023
votes: 0
tags: [forum, low_fitness, low_sharpe, concentrated_weight]
---

# 【Alpha灵感】MEA地区靠SUE模板点亮了Fnd

## Observations
- [summary] JY35107
作者提供的思路，具体文章链接如下：

https://support.worldquantbrain.com/hc/zh-cn/community/posts/35837735141015--Alpha%E6%A8%A1%E6%9D%BF-%E6%A0%87%E5%87%86%E5%8C%96%E7%9B%88%E5%88%A9%E6%84%8F%E5%A4%96-SUE%E5%9B%A0%E5%AD%902-%E5%8D%87%E7%BA%A7%E7%AF%87-%E5%85%A8%E5%B8%82%E5%9C%BA-%E6%A8%AA%E5%90%91%E6%97%A0%E7%97%9B%E7%82%B9%E5%A1%94-Anl-Fnd-%E9%99%84%E6%A8%A1%E6%9D%BF

当时我的 MEA 地区就只剩下 Fnd 还没点亮，由于该数据类型是VEC，一直很难找到合适的因子，直到偶然逛论坛的时候，发现了JY作者分享的SUE升级版模板：

全新升级版SUE因子！

`ts_av_diff(x, 120)/ts_std_dev(x, 220) //x为eps相关主信号`

刚开始我直接把转换后的vec字段套用进去x，但是效果不佳；虽然PC是很低，但是sharpe和fitness并没有达标。不过，这已经比我自己测试时出现的Weight concentration 14.88% is above cutoff of 10%的warning好多了。

所以这个时候我就想在外面再套一层rank和调整一下 d (天数) 和 decay，虽然调整了很久还是没有达标。

在这个时候我已经不知道该怎么调整才能达标了，最后去问了AI，它让我把里面的字段再重新筛选一遍，我就只能把差sharpe就达标的因子放进代码里筛选了一遍，最终才达标提交。

好在JY作者的SUE模板地基够扎实，再加上MEA是新推出的地区，才能够完美跑出一个PC0.3621的因子提交。

不知道如果是各位老师，如果卡在了只差sharpe就达标的地方，会怎么手搓呢？非常期待老师们的答疑，万分感谢！祝愿大家节节高升！！ღ( ´･ᴗ･` )
- [code_template] `ts_av_diff(x, 120)/ts_std_dev(x, 220)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[LOW_FITNESS]]
