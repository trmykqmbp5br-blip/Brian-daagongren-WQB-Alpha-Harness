# Theme Track Hypothesis Spec (b2, explore)
Region=EUR Universe=TOP800 D1 channel=RA (unique_ops>8 or fields>3 per expr)

## Difficulty assessment
- Pool b1 (5 rows) all weak: best Sharpe 0.37 (anl69 LTG), targetprice tribes ~0, analyst_revision 0.25, fnd23 ROE -0.17. All UNKNOWN with LOW_SHARPE/LOW_FITNESS/LOW_2Y.
- Sibling eur_ra_2026W49/b4: fnd23 ratios + mdl26 ARM simple blends dead (best 0.37).
- Dead-path EUR/TOP800 old datasets max Sharpe 1.03.
=> Theme pool difficulty: HIGH. Pivot field families: dividend-projection vs implied-vol mismatch (S1), analyst-coverage uncertainty spread, quality-momentum gated, LTG cross-source fusion.

## Falsification rule
If b2 best Sharpe < 0.80 (QUICK) across 8 legs, declare EUR slow-quality theme family dead in this campaign and stop burning legs on it.

## Batch plan (8 legs)
1. S1 cross-source: rank(dividend projection) * rank(-iv discount rate), group_neutralize industry.
2. S1 variant: rank(LTG dif) * rank(-stddev targetprice), group_neutralize industry.
3. S2 double-group winsorize zscore sum on anl16 ratings (country-style -> sector).
4. Original: trade_when gated fnd23 quality momentum (ebit/assets delta).
5. Original: analyst revision spread pulse with ts_delta level amounts.
6. Original: quantile gaussian on iv_growth_ear vs iv_discount_rate spread.
7. Original: star dividend projection ts_rank long-horizon with cap rank tilt.
8. Original: fnd23 multi-quality sum in rank space with sector group_zscore.
