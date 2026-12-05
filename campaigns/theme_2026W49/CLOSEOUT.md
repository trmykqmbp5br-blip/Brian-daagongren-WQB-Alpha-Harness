# Theme Track Close-out (theme_2026W49)
Date: 2026-12-05 | Operator: theme-track subagent

## Difficulty assessment
EUR TOP800 D1 theme pool = HIGH difficulty / LOW expected value:
- 2 campaign batches (5+8=13 legs), all REJECT, best Sharpe 0.42 (leEp2XL2, star_val dividend projection momentum x cap/beta tilt), gap to limit 1.58 is structural (signal absence), not hygiene.
- Sibling evidence: eur_ra_2026W49 b1-b4 (13 legs) best 0.37; dead-paths already records EUR/TOP800 old-dataset ceiling 1.03.

## Proven dead (this campaign, QUICK tier, EUR/TOP800/D1)
- b1: anl69 LTG ts_rank diff (0.37), stddev/targetprice tribes uncertainty drift (-0.04), analyst_revision earn/rev spread (0.25), fnd23 ROA gaussian (-0.17)
- b2: star_val divproj + mdl38 IV cross-source (0.10), anl69 LTG x targetprice spread (0.29), anl16 ratings sum (0.23), fnd23 quality trade_when (0.27), mdl26 ARM revision pulse x LTG (0.32), targetprice gated momentum (0.05), divproj momentum tilt (0.42), fnd23 multi-quality sector rank (0.20)

## Pyramid bucket status
EUR x D1 x {analyst, fundamental, model, star_val/option-lite} = 4 categories tried, all same-bucket-class (slow-quality RA). No 3-in-bucket multiplier path viable at current signal strength.

## Precheck gate learnings (campaign-local)
1. >=3 rank(reverse(...)) branches in one add-tree => stacked-weapon REJECT
2. trade_when core mixing reverse + ts_delta on same branch => stacked-weapon REJECT
3. RA slot per-leg: distinct ops >8 OR non-group fields >3 (Lesson 61)
4. Expression length cap 400; same-bucket share <=0.5 (mix 3f/4f/6f legs to balance)

## Remaining capacity recommendation
If parent re-opens Theme track: pivot to EUR D0 or EUR TOP1200/TOP2500 with pv1-based fast families, or request new dataset access; do not re-enter slow-quality analyst/fundamental families at QUICK tier.
