---
title: "【单杠杆】divide(x, ts_mean(x, 长窗))：一次同时完成去拥挤和时序标准化的自归一化"
type: forum_insight
permalink: memory/forum_insights/forum_43260556838679_-divide-x-ts_mean-x
item_id: 43260556838679
votes: 0
tags: [forum, low_sharpe]
---

# 【单杠杆】divide(x, ts_mean(x, 长窗))：一次同时完成去拥挤和时序标准化的自归一化

## Observations
- [summary] 分享这个战役里性价比最高的单杠杆。一个 rank 包裹的基本面信号，长期卡在 Sharpe 1.03，加了一个看起来很普通的分母后直接跳到 1.59：
`rank(ARC信号) + rank(divide(liqcoeff, ts_mean(liqcoeff, 750)))`
这个结构在做三件事：

量纲归一
：分母是字段自身的长窗均值，任何量纲/规模效应都被除掉了，横截面可比；

突刺归一
：分子上的短期异常值被放回它自己的历史尺度里衡量——对 liqcoeff 这种分布极偏的字段，比 winsorize 温和得多；

去拥挤
：所有人都在用原始水平量，而"当前值相对自身历史均值的位置"是另一套正交信息，互相关结构随之改变。

和两个容易混淆的近亲对比：

`ts_mean(x, N)`
直接平滑源信号：
反效果
，CW 反升（平滑把所有人信号推向同一方向）；

`ts_delta(x, N)`
：纯增量，丢掉了水平信息，适合动量型不适合结构型信号。

窗口选择上，750（约 3 年）在我们的基本面字段上明显好于短窗——短窗会把季节性当成"异常"。这个模板最大的好处是
几乎零信息损失
：它不截断、不平滑，只是换了参照系。
这个案例最终 FailedRA=1（唯一墙还是 CW），但它证明了"换参照系"是被低估的增量来源。大家有没有试过用字段自身历史做分母的自归一化？在什么字段上效果最好？
- [code_template] `ts_mean(x, 长窗))`
- [code_template] `rank(ARC信号) + rank(divide(liqcoeff, ts_mean(liqcoeff, 750)))`
- [code_template] `ts_mean(x, N)`
- [code_template] `ts_delta(x, N)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[LOW_SHARPE]]
