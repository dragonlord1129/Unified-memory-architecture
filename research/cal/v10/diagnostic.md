# One additional timing check

This is a retrospective diagnostic using existing simulated batch cycles. The original
aggregate results are known. The following rule is fixed before computing the diagnostic
outcomes, with no fitting or tuning to individual cases.

1. Assume the scheduled period p used in each archived experiment. Use L = lcm(p,2).
   For nonperiodic image schedules, use the original two-launch hypothesis throughout,
   including the prefix before a programmed demand change.
2. Calibrate matched totals at 2 through L+2 for each candidate. Evaluate one additional
   point per candidate at L+3 (5 for a span of two, 9 for six), the first extrapolation
   of anchor 3. Reject the entire profile if **any** candidate has a nonzero residual
   against T(3) + T(L+2) - T(2). Do not update the predictor using that point.
3. Score only later archived targets. In the image study use the original long-target
   grid 11 through 40, leaving unused all short observations outside the rule.
   On the original and serial grids exclude the check point from all reported
   denominators. A rejection means that direct simulation would be required for
   later targets. A pass does not establish recurrence.
4. Record timing errors (any candidate differs), ranking misses (predicted pick slower
   than measured minimum) and predicted lead over the second fastest candidate.
   Preserve the published tie order G, P, D restricted to available candidates.
   Count incorrect predictions on accepted profiles separately from rejections.
   Timing and ranking failures on rejected profiles are scored counterfactually
   by extrapolating anyway, never credited as successful predictions.
5. Compare original G/P/D sweeps under both policies, the serial P/D sweep, and
   the 4/2 service slice P/D with and without grant stalls. Also score G/P/D on the
   two image filters with periodic, irregular and permanently changing demand.
   The fixed-service slice overlaps the original sweep. Counts across these collections
   must not be added as independent validation cases.
