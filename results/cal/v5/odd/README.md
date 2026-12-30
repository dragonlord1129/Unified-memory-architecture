# Prospective centered-difference test

This snapshot fixes the workload, calibration, formulas, target grid and architecture choices before the long runs. The primary question is how often the timing-only odd pair selects a slower design under **fixed demand**. Evaluate all 378 fixed and 756 irregular choices separately. Irregular schedules are a stress test. No fallback, retuning, exclusions or replacement seeds. Predictions and costs use each candidate's own short runs.

- Four jobs of 80, 128 or 160 words. Circular indices. The accelerator updates each element to x[i] + 2 w[i] (x[i+16] − x[i−16]) + w[i] modulo 65536.
- Each launch uses 2, 6 or 10 checksum blocks under fixed strided demand. Irregular demand selects b or 3b+2 blocks from the same job prefix with seed 43 or 109. Grant spacings are 2, 4 and 6 cycles, DMA read spacings 2 and 7.
- Calibration uses R=1,2,3. Seven unseen targets are 5, 8, 11, 16, 23, 32, 40. Architecture order is global sharing, precise sharing, DMA. The first predicted minimum wins. Every actual minimum is acceptable.
- Odd = T(3) + (R−3)(T(3)−T(1))/2. Odd with two anchors uses T(q) and R−q instead, with q=2+(R mod 2). Compare the adjacent line, ordinary least squares, a single interval from launch two to three (I3), and the same interval with two anchors (I23).
- Report misses, total and worst relative loss, mean absolute error in DMA minus fastest shared time, maximum individual time error, unique minima and per-profile calibration cycles. Record elapsed wall time separately on a replay with identical compilation, worker count and verification for direct and calibrated paths.

Run from the repository root with assertions enabled. Audit the short files with `python3 -B research/cal/v5/odd.py audit`. Generate targets only after the freeze with `python3 -B research/cal/v5/odd.py target` on a built checkout that has no targets.csv. For a new freeze first move this entire data directory out of a disposable copy and run `python3 -B research/cal/v5/odd.py freeze`.
