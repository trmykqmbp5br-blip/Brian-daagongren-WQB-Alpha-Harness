---
title: "【Alpha Idea】RSI指标计算及应用"
type: forum_insight
permalink: memory/forum_insights/forum_34423531172375_-alpha-idea-rsi
item_id: 34423531172375
votes: 0
tags: [forum, general]
---

# 【Alpha Idea】RSI指标计算及应用

## Observations
- [summary] 参考原文：
用公式解释的相对强弱指数 （RSI） 指标

1.计算【RSI】

放在brain上实现为：

window=5;

A=ts_sum(returns>0,window);

B=ts_sum(returns<0,window);

RSI=100-abs(100/(1+A/B));

2.总结了下文中大概提到了三种交易信号：

（1）rsi大于70为超买状态，做空；rsi小于30为超买状态，做多

（2）价格创造新低，但是rsi指标未创新低，rsi背离做多；（2）价格创造新高，但是rsi指标未创新高，rsi背离做空

（3）rsi长期处于超卖状态30以下，向上突破30后，又回撤下来未跌破30，rsi摆动拒绝做多；rsi长期处于超卖状态70以上，向下跌破70后，又升高，但升高未超过70，rsi反向摆动拒绝做多

第一点太过简单，实现了下，结果不是很理想，这里就不多做赘述了，我们从背离开始：

先实现以下底背离：价格创造新低，但是rsi指标未创新低，rsi背离做多

alpha初始实现如下：

A=ts_sum(returns>0,5);

B=ts_sum(returns<0,5);

RSI=100-abs(100/(1+A/B));

and(ts_arg_min(close,21)==0,ts_arg_min(RSI,21)!=0)

效果不是很好，再来看看顶背离：价格创造新高，但是rsi指标未创新高，rsi背离做空

alpha初始实现如下：

A=ts_sum(returns>0,5);

B=ts_sum(returns<0,5);

RSI=100-abs(100/(1+A/B));

and(ts_arg_max(close,21)==0,ts_arg_max(RSI,21)!=0)
- [code_template] `ts_sum(returns>0,window)`
- [code_template] `ts_sum(returns<0,window)`
- [code_template] `ts_sum(returns>0,5)`
- [code_template] `ts_sum(returns<0,5)`
- [code_template] `ts_arg_min(close,21)==0,ts_arg_min(RSI,21)!=0)`
- [code_template] `ts_arg_max(close,21)==0,ts_arg_max(RSI,21)!=0)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
