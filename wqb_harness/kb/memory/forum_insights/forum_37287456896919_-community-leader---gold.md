---
title: "【Community Leader -因子构造 💎】GOLD筑基期，做JPN副本的一个思路"
type: forum_insight
permalink: memory/forum_insights/forum_37287456896919_-community-leader---gold
item_id: 37287456896919
votes: 0
tags: [forum, low_sharpe]
---

# 【Community Leader -因子构造 💎】GOLD筑基期，做JPN副本的一个思路

## Observations
- [summary] 自从ASI加了Japan Robustness Sharpe Test之后，发现做ASI的alpha难度陡增，十不存一，能不能过test感觉和开盲盒一样，和GOLD小伙伴一样，感觉亟需一个提高效率的办法。

在了解EUR的risk70数据的时候，注意到这个Great Britain Country Factor Loading的使用率非常高，一直很纳闷，难道这里有什么特别的打开方式吗？

直到最近刷到Tiger大佬之前的一个
关于JPN的帖子
，想到是不是factor loading也可以类似market cap拿来处理JPN的问题？

于是，就形成了一个做JPN副本的一个思路：

`if_else(abs(rsk70_mfm2_asetrd_cnt_jpn), sig, NaN)`

使用rsk70_mfm2_asetrd_cnt_jpn做loading mask，先在有JPN有factor loading的sub universe上做回测，如果可以通过各种测试，那么既可以考虑直接提交，又可以回到ASI的整个universe上再做回测，这样理论上过Japan Robustness Sharpe Test的把握也会大一些。

举个这几天提交的例子：

先使用JPN的loading mask，挖出一个可以过测试的alpha：

然后，我们在Visualization界面再看下JPN部分的占比：

最后，去掉loading mask，回到ASI的整个univese，再跑一下回测，发现就得到一个可以提交的alpha：

过程中注意到的几个问题：

1. JPN Sharpe和JPN Robustness Sharpe是两个度量，两者还有差别

2. 使用mask之后，pnl主要贡献确实来自JPN（在上面的例子，pnl图最高的那条线来自JPN），但是并不能把非JPN的影响完全去除

3. 使用mask之后，得到的JPN Robustness Sharpe和在ASI整个universe得到的JPN Robustness Sh
- [code_template] `if_else(abs(rsk70_mfm2_asetrd_cnt_jpn), sig, NaN)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[LOW_SHARPE]]
