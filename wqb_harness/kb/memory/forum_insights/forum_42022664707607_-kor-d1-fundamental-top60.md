---
title: "【经验分享】KOR D1 Fundamental因子在TOP600的高Sharpe发现 — 附Python Alpha参数优化实录"
type: forum_insight
permalink: memory/forum_insights/forum_42022664707607_-kor-d1-fundamental-top60
item_id: 42022664707607
votes: 0
tags: [forum, high_turnover, low_sharpe, concentrated_weight, low_margin]
---

# 【经验分享】KOR D1 Fundamental因子在TOP600的高Sharpe发现 — 附Python Alpha参数优化实录

## Observations
- [summary] 最近在KOR D1区域做了一轮系统性回测，找到了一个Fundamental大类下被低估的信号模式，跟大家分享一下。\n\n背景：KOR D1唯一可用universe是TOP600（TOP3000/TOP2000/TOP1000全部报错），这点之前论坛好像没人明确提过。我花了很长时间才确认这个限制。\n\n回测发现：\n- 数据类别：Fundamental\n- 核心字段组合：fnd17_yield（分红率）和 fnd10_pe_ttm（市盈率TTM）做rank差\n- 表达式模板：rank(ts_backfill(fnd17_yield, 126)) - rank(ts_backfill(fnd10_pe_ttm, 63))\n- 最优中性化：STATISTICAL（Sharpe从INDUSTRY的0.85提升到1.76）\n- 最优decay=8, truncation=0.06\n- IS Sharpe: 1.76（在TOP600下）\n- IS Turnover: 0.28\n- IS Margin: 6.2bp\n\n最惊讶的是在MARKET中性化下这个信号完全消失（Sharpe降到0.3），说明这不是beta敞口，而是纯Alpha。\n\nPython Alpha移植经验：\n我尝试把这个表达式移植为Python Alpha，发现效果更好。关键在于：\n1. 设置lookback=180（必须大于ts_backfill窗口，我实测150不够用）\n2. 在Python里手动实现group_zscore做行业内标准化（直接用np.nanmean/np.nanstd即可，引擎会自动处理NaN）\n3. 结尾记得.astype(np.float32)\n\nPython版本在TOP600下Sharpe达到了2.08，比FastExpr版本还高，说明自定义的rank实现比引擎内置的更精细。\n\n需要特别注意：KOR的Fundamental数据有季节性，每年4-5月（年报季）信号最强，12-1月信号最弱。建议在年报季提高权重。\n\n附：Python代码片段供参考\n```python\n# lookback=180 是安全值，实测200也能跑通\ndef alpha(data):\n    f1 = data.f[-1] - np.nanmean(data.f[-126:], axis=0)  # fnd17_yield 去均值\n    f2 = data.f[-1] - np.nanmean(data.f[-63:], axis=0)    # fnd10_pe_ttm 去均值\n    r1 = cross_sectional_rank(f1)\n    r2 = cross_sectional_rank(f2)\n    return (r1 - r2).astype(np.float32)\n```\n\n欢迎大家复现验证，也想知道其他人在KOR下有没有更好的Fundamental字段推荐。
- [code_template] `rank(ts_backfill(fnd17_yield, 126)) - rank(ts_backfill(fnd10_pe_ttm, 63))`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
