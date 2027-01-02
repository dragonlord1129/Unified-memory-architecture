# Periodic calibration comparisons

Run `python3 -B research/cal/v10/pairs.py` from the repository root to recompute the two CSV files and check them against the published copies. Append `--save` to regenerate the files. Python 3.9 or later is sufficient. This is a retrospective replay of complete batch times. The script never launches a simulator or reuses any target as a calibration run.

## Inputs

The pipelined processor uses global sharing G, precise sharing P and split DMA D. The A grid uses alternating arbitration from `results/cal/rtl/alternate.csv` and `results/cal/rtl/triple.csv`. The C grid uses CPU priority from `results/cal/v5/priority.csv`. The serial processor S uses P and D under alternating arbitration from `results/cal/v8/processor.csv`. The priority policy has no effect on D. The shared designs have no DMA pacing parameter, so their measurements are reused across DMA speeds.

A policy-specific profile fixes the kernel, size, job count, checksum demand and schedule, grant spacing and DMA spacing. There are 48 profiles per schedule per source. Each profile gives eight targets for period p = 2 and nine for p = 3. The pipelined CPU has 192 such profiles across A and C, the serial CPU has 96. Reusing the same profile at several launch counts means the decisions are related. The counts are descriptive of this grid.

## Predictors

For each design let L = lcm(p, 2). A pair (i, j) predicts T(i) + (R - i) [T(j) - T(i)] / (j - i). Adjacent uses (2, 3), CPU pair uses (2, 2+p) and joint pair uses (2, 2+L). The last two coincide when p = 2. Sensitivity checks use every other p-separated pair in the window from 2 through 2+L. These shifted pairs exist only for p = 3.

CPU totals and matched totals instead use the slope through (2, 2+d) and the target-specific anchor q = 3 + ((R - 3) mod d). They predict T(q) + (R - q) [T(2+d) - T(2)] / d. CPU totals use d = p and matched totals use d = L. Numbers of short runs describe the full sweep. A single target may need fewer anchors. Two-run methods can require different simulated cycles.

## Output

In `results/cal/v10/pairs.csv`, each row summarizes one group and one method. The groups overlap. Rows beginning with A, C or S split results by source and schedule. Rows beginning with kernel summarize adjacent calibration on the pipelined CPU across both policies. An inexact target has at least one incorrect design time, even if the prediction identifies a fastest design. Lost cycles are summed over that row. Maximum timing error is the largest absolute error over all individual design times.

In `results/cal/v10/pairs_misses.csv`, every miss records one target and predictor. The gap is DMA cycles minus fastest shared cycles. The predicted gap and maximum absolute timing error are stored as integer numerators with their shared denominator. Gap and pace columns retain the simulator's raw parameters. Add two cycles to recover each physical spacing. Predicted ties select G, P, D in that order among available designs. Measured ties count as correct. The loss percentage is 100 times the excess over the fastest measured time divided by that fastest time. All comparisons, including loss greater than 5%, use integer arithmetic. Only summary displays round results.
