---
title: "【Alpha idea 】全天候策略 all-weather strategy"
type: forum_insight
permalink: memory/forum_insights/forum_33169668224919_-alpha-idea-all-weather-s
item_id: 33169668224919
votes: 0
tags: [forum, high_turnover, low_sharpe, concentrated_weight]
---

# 【Alpha idea 】全天候策略 all-weather strategy

## Observations
- [summary] 全天候策略，是指在不同市場情況下，仍能取得不俗回報的投資策略。

https://www.investopedia.com/terms/a/allweatherfund.asp

通過合理分配高增長，穩定性強，風險的股票，實現在不同情況仍有穩健收益。

猜想：高增長的股票的volume必然有劇烈變化，收息的股票則追求穩定。

`highret=rank(returns)>0.7; highvol=ts_std_dev(vwap,130)>0.7; lowvol=ts_std_dev(vwap,130)<0.3; highdiv=rank(est_dividend_ps)>0.7; factor=0.4*(highret==1 && highvol==1)+0.4*(lowvol==1 && highdiv==1); factor`

sharpe 雖然爲負，但證實了signal存在。

改良版：問過deepseek后，向不同市場分散投資更能確保穩健行，遂加入fn_oth_income_loss_fx_transaction_and_tax_translation_adj_a。加入新聞的確保股價不會經常受負面消息波動，並用return_assets測量公司對資產的運用。

`highret=rank(returns)>0.65;`

`highvol=ts_std_dev(vwap,130)>0.75; lowvol=ts_std_dev(vwap,130)<0.25; highdiv=rank(est_dividend_ps)>0.7; divStability=rank(ts_std_dev(est_dividend_ps,520)); factor=0.3*(highret==1 && highvol==1)+0.2*(lowvol==1 && highdiv==1 )+0.3*(highret==1 && rank(ts_mean(return_assets,252))>0.9)+0.3*(-ts_corr(news_spy_close,close,130)>0.6)-0.3*(rank(ts_mean(fn_oth_income_loss_fx_transaction_and_tax_translation_adj_a/operating_income,130))>0.55); trade_when(abs(vwap-ts_mean(vwap,200))/ts_mean(vwap,200)>0.1,-factor,-1)`

結果：

turnover 仍有改善空間，而且加入更多的因子能提高alpha的全面性，進一步提高收益。

在微調settings 后: decay 12, Delay 1, truncation 0.05 取得最後成果

`highret=rank(returns)>0.65; highvol=ts_std_dev(vwap,130)>0.75; lowvol=ts_std_dev(vwap,130)<0.25; highdiv=rank(est_dividend_ps)>0.8;`
- [code_template] `rank(returns)`
- [code_template] `ts_std_dev(vwap,130)`
- [code_template] `rank(est_dividend_ps)`
- [code_template] `rank(ts_std_dev(est_dividend_ps,520))`
- [code_template] `rank(ts_mean(return_assets,252))>0.9)+0.3*(-ts_corr(news_spy_close,close,130)>0.6)`
- [code_template] `rank(ts_mean(fn_oth_income_loss_fx_transaction_and_tax_translation_adj_a/operating_income,130))>0.55)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
