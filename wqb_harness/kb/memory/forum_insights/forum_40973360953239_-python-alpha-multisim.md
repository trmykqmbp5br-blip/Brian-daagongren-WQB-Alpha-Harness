---
title: "[Python Alpha] 三个容易踩坑的点：multisim / lookback / 嵌套 ts（附单次提交示例）"
type: forum_insight
permalink: memory/forum_insights/forum_40973360953239_-python-alpha-multisim
item_id: 40973360953239
votes: 0
tags: [forum, general]
---

# [Python Alpha] 三个容易踩坑的点：multisim / lookback / 嵌套 ts（附单次提交示例）

## Observations
- [summary] 最近在用 Python Alpha + API 做批量回测，踩了几个坑，整理一下，希望对同样在写脚本的同学有用。

1. Python 不支持 multi-simulation

如果 POST /simulations 时 body 是 数组（一次提交多条表达式），可能会收到：
Python language is not supported for multi-simulations.
处理方式： 改成 单次提交（每次一个 dict），用 asyncio + Semaphore 控制并发即可。这和 FASTEXPR 的 multisim 不是同一套逻辑。

2. lookback 不是「越大越好」

settings.lookback 决定每天 data.xxx 的历史行数（大约 lookback + 1 行）。
表达式里最大窗口是 120 → lookback 至少 120，两步 ts 链建议 252+
设得过大：回测更慢，多出来的天数若算子用不到，收益未必更好
简单记：lookback ≈ 公式里最长 ts 窗口（两步链要加在一起）。

3. 嵌套 ts_* 不能简单套娃

FASTEXPR 里可以写：
ts_av_diff(ts_sum(x, 120), 240)
Python 里若写成 _ts_av_diff(_ts_sum(data.x, 120), 240) 往往不对，因为内层 _ts_sum 已经变成 当天截面 [N]，不再是 [T, N]。
可行写法： 先用 _rolling_ts 生成中间序列，再套外层 ts，例如：
_r0 = _rolling_ts("ts_sum", data.my_field, 120)
a = _ts_av_diff(_r0, 240)

4. trade_when 的 Python 写法（小例子）

cond = data.pcr_vol_all > 1.0
spread = data.implied_volatility_call_180 - data.implied_volatility_put_360
series = np.where(cond, spread, -1.0)  # reverse(1) -> -1
filled = _ts_backfill(series, 5)
a = _signed_power(_normalize(filled), 2)
trade_when 本质是 np.where；reverse(1) 即 -1。

5. settings 小抄（Python）

不要用 FASTEXPR 专用的 unitHandling=VERIFY、nanHandling=ON
需要：language: PYTHON、lookback、常规 region / universe / delay / decay / neutralization
- [code_template] `ts_av_diff(ts_sum(x, 120), 240)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
