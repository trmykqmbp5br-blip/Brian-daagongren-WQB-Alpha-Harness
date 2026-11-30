---
title: "super alpha经验分享"
type: forum_insight
permalink: memory/forum_insights/forum_34085795398935_super-alpha
item_id: 34085795398935
votes: 0
tags: [forum, self_correlation]
---

# super alpha经验分享

## Observations
- [summary] 事先声明，由于我也刚刚有提交super alpha的权限大概十天左右，所以这篇帖子只是针对新手分享一下我的super alpha筛选和提交思路。

super alpha的表达式分为两部分，第一部分是selection，也就是选择；第二部分是combo，也就是怎么把选择出的alpha进行组合。对于我来说我觉得提交super alpha最大的难点在于如何通过相关性测试，因为每当我测出来一个效果比较好的super alpha总发现有人提交过，相关性大于0.7，所以提交不了，这一点也和普通alpha一样。接下来分别针对两个步骤分享一下。

首先是selection部分，由于我是刚刚有的super alpha提交权限，目前顾问等级还是gold，所以我只能用自己提交过的alpha进行筛选，按教程里的说法如果是expert那么可以用同一所大学里提交过的alpha进行选择；如果是master可以用同一个国家提交过的alpha进行选择；如果是grandmaster那么可以用所有人的regular alpha进行选择。因此对于新手来说尽量分散自己的alpha是确保能提交super alpha的第一步。尤其是对于提交regular alpha数量不太够的region而言，由于select的数量最低限制是10个，所以如果在一个region里提交的alpha数量本身都不足10个那么肯定没办法在这个region里提交super alpha（对于gold等级）。其次是在提交regular alpha时要抓紧选择alpha的category，这样在选择时就可以根据分类进行alpha选取。

然后是combo的表达式，我看了些别人的经验其实selection做的好那么要通过相关性测试还是比较容易的，但对于我这样的新手而言能用来选择的alpha还太少，所以同时也要在combo表达式和回测选择上下功夫，我个人的经验是多进行neutralization和universe的组合，然后找出来相关性比0.7稍大的回测参数，最后再调整combo expression，如果combo expression调整后能比“1”（黑色的线）效果更好那么通过相关性测试的可能性会很高。

最后分享一个我最常用的combo expression，在USA delay 1上的测试效果要比统一权重的combo expression好一些：

stats = generate_stats(alpha);

ts_decay_exp_window(ts_std_dev(stats.returns,125),250)

ps：非顾问期间提交的alpha也能在提交super alpha的时候进行选择，估计这也是非顾问时提交的alpha唯一的作用了吧……
- [code_template] `ts_decay_exp_window(ts_std_dev(stats.returns,125),250)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[SELF_CORRELATION]]
