---
title: "【Alpha灵感】使用nip族数据点亮news塔"
type: forum_insight
permalink: memory/forum_insights/forum_40847481080087_-alpha-nip-news
item_id: 40847481080087
votes: 0
tags: [forum, self_correlation]
---

# 【Alpha灵感】使用nip族数据点亮news塔

## Observations
- [summary] 根据之前
点亮sentiment塔
的经验，我们发现：相关性算子+FAST neutralization的组合比较适合处理sentiment的数据。考虑到news数据和sentiment数据经常有很强的关联性，所以自然地，我们想到在EUR的news塔也使用一下这个组合，看是不是可以跑出一些不错的alpha。

考虑几个基础的相关性模版：

`ts_corr(fld, returns, ndays) ts_covariance(fld, returns, ndays) ts_regression(returns, fld, ndays, lag = 0, rettype = 2)`

在EUR地区D0/D1回测下来，我们发现：

`nip(news impact projection)-字段在相关性模版下面经常有不错的表现`

在news18(Ravenpack News Data)，我们可以找到不少此类字段。通过搜索，后来我们发现其实可以在更多数据集找到类似包含nip字符串的字段。比如，在EUR D0，容易找到一些来自news和pv87的字段：

不同的nip字段跑下来还有一些区分度，替换着用，可以降低相关性：

总结：相关性算子+FAST neutralization+nip字段，在EUR地区的D0/D1出PPA还是非常容易的，后续结合一些ts算子和group算子控制下PC仍然可以出一些不错的RA。抛砖引玉，有待小伙伴们继续挖掘。
- [code_template] `ts_corr(fld, returns, ndays) ts_covariance(fld, returns, ndays) ts_regression(returns, fld, ndays, lag = 0, rettype = 2)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[SELF_CORRELATION]]
