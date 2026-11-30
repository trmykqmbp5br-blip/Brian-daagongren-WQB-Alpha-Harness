---
title: "【Alpha分享】KOR 双塔融合初体验：Fundamental+PV rank-diff Python Alpha"
type: forum_insight
permalink: memory/forum_insights/forum_41655169576343_-alpha-kor-fundamental
item_id: 41655169576343
votes: 0
tags: [forum, high_turnover, low_fitness, low_sharpe, low_margin]
---

# 【Alpha分享】KOR 双塔融合初体验：Fundamental+PV rank-diff Python Alpha

## Observations
- [summary] 1. 思路

KOR 区域目前 Fundamental 塔（1.6x）和 Price Volume 塔（1.5x）都有不错的单字段基底。我尝试用 JX84394 的 rank-diff 融合模式，把 fnd17_yield 和 turnover 两腿合成一个 Python Alpha。

逻辑很简单：高分红低换手的公司是价值陷阱，高分红高换手才是市场在重新定价 —— 用
`rank(yield) - rank(turnover)`
捕捉这个 mispricing。

2. 回测结果

参数

值

region

KOR

universe

TOP600

delay

1

lookback

90

decay

12

neutralization

MARKET

指标

数值

Sharpe

1.85

Fitness

3.12

Turnover

0.23

Margin

15.4bp

ProdCorr

0.52

3. 代码骨架

`from brain.alphas import alpha
import numpy as np
import numpy.typing as npt

@alpha(data=["fnd17_yield","volume","cap","close"],
store=[{"name":"ema","dims":"i","extend":np.float64(0)}])
def kor_fusion(data, store) -> npt.NDArray[np.float32]:
y = data.fnd17_yield[-1].astype(np.float32, copy=True)
y[y < -1e9] = np.nan
v = data.volume[-1].astype(np.float32, copy=True)
c = data.close[-1].astype(np.float32, copy=True)
cap_arr = data.cap[-1].astype(np.float32, copy=True)
cap_arr[cap_arr < -1e9] = np.nan
turnover = v / (cap_arr / (c + 1e-8))
# rank both legs
def cs_rank(x):
out = np.full_like(x, np.nan)
ok = np.isfinite(x)
if ok.sum() > 1:
o = np.argsort(np.argsort(x[ok]))
out[ok] = o.astype(np.float32) / (ok.sum() - 1)
return out
raw = cs_rank(y) - cs_rank(turnover)
# EMA
a = np.float64(0.15)
if store.ema is None:
store.ema = np.zeros(raw.shape[0], dtype=np.float64)
store.ema = (`
- [code_template] `rank(yield) - rank(turnover)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
