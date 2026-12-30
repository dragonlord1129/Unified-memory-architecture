# Phase, buffer and arbitration measurements

[Reproduction guide](../../../research/cal/v5/) · [RTL](../../../rtl/) · [Executed PYNQ notebook](KD240_Results.ipynb)

## Physical KD240 campaign

One complete run of 28 conditions in 30 shuffled rounds checked 840 batches and 430,080 words. [All counters and output digests](capture/) include four JSONL files with the board model, clock, hashes, command numbers and per-trial readbacks. [Measured cycles and waits](capture/measured.csv) and [paired gaps](capture/gaps.csv) are in FPGA cycles, excluding the Python host. See [implementation](implementation.csv) and [Vivado reports](routed/).

| Workload | Launches | Alternating, best shared | CPU first, best shared | DMA |
|---|---:|---:|---:|---:|
| Matrix | 13 | 114,771 | 159,671 | 117,843 |
| Matrix | 22 | 194,655 | 272,469 | 194,659 |
| Sharpen, bands | 13 | 25,431 | 36,117 | 31,464 |
| Sharpen, irregular | 23 | 44,173 | 57,555 | 49,206 |

## RTL studies

- [Paired comparisons](legacy.csv) cover two priority policies on the original [alternating and three-phase schedules](../rtl/). See the [119 sign changes](reversals.csv) and [elapsed simulation times](wall_periodic.csv).
- [Image profiles](summary.csv) cover the two modular filters. The local freeze binds short.csv, forecasts.csv and their generator. targets.csv contains held-out results. The adaptive fallback uses six early counts to check a two-launch period. If the residual is positive, it uses counts 3 through 10 for a six-launch check. Direct evaluation occurs when the predicted lead is at most twice the final maximum absolute residual times ceil((R−2)/k). The residual need not bound future errors.
- [Centered-difference forecasts](odd/) were published before the long runs. The [summary](odd/summary.csv) separates previous and new data. All methods ranked the 378 fixed cases correctly. Odd pair missed 2 of 756 irregular choices. It made no mistakes on the [75 separately selected crossover tests](odd/near/), while the adjacent rule missed seven. [Wall times](odd/wall.csv) cover the fixed grid only.
- The new kernel and crossover tests are RTL experiments. The hardware notebook covers FIR, matrix and sharpening. Do not add earlier partial reruns to the complete campaign.
