---
title: "关于提高Robust Universe Sharpe的方法的一点小技巧"
type: forum_insight
permalink: memory/forum_insights/forum_36591907737111_-robust-universe-sharpe
item_id: 36591907737111
votes: 0
tags: [forum, low_sharpe, low_robust_universe_sharpe]
---

# 关于提高Robust Universe Sharpe的方法的一点小技巧

## Observations
- [summary] 如果我每得到一个因子是这种状态，就差一点了，特别是在印度区，那么可以尝试以下三个方面来调整Universe Sharpe

1.调整设置Neutralization，发现设置为industry后会有明显好转

2.在原有因子的基础上 添加市值过滤，提高小盘股表现，比如：

ts_rank(cap,252))

发现会有明显变化，但是Universe Sharpe又降低了一些，但还是比最初的高点

3.最后放大招：
`使用非线性函数提高稳健性，这一点很好用，也很灵活`

`主要就是sign,power,log和ts_op的配合使用，发现效果还可以`

有明显改善，这还只是加入sign的结果

接着再加入log配合

明显又有改善

继续尝试，

将市值排名过滤和非线性函数结合，终于成功啦！

希望这点小建议能对大家有所帮助！
- [code_template] `ts_rank(cap,252))`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[LOW_SHARPE]]
