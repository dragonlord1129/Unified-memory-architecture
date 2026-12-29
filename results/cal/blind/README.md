# Prospective RTL validation

[Commit 92d06ba](https://github.com/dragonlord1129/Unified-memory-architecture/commit/92d06ba) fixed the generator, short measurements, predictions, tie rule and fallback flags before the target runs. The [freeze](freeze.json) binds the four files by SHA-256. This tests extrapolation on two new kernel families with short calibration on each profile. The developers designed the workloads. It is not a third-party blind trial or a physical-board experiment.

## Workloads

Each of four jobs repeatedly updates a vector modulo 65,536. Indices wrap around the vector.

- Shuffle adds a per-element weight to the value 48 positions ahead.
- Coupled adds a weight and twice the product of the two neighbors at offsets −16 and +16 to the current value.

We varied vector size (80 or 128), checksum blocks (2 or 6), grant gap (0, 2, 4), DMA pace (0 or 5) and CPU schedule. Fixed demand uses a strided checksum. For irregular demand, a CPU load and branch selects either b or 3b+2 blocks from a 40-entry table generated with seed 17 or 83. Every job restarts at the same prefix. This is deterministic synthetic variation. It does not measure interrupts or a multitasking OS.

There are 144 profiles. Shared-memory runs are reused across DMA paces, so 864 distinct short RTL runs and 2,016 distinct withheld runs cover 1,008 choices among global sharing, precise sharing and overlapping DMA. Reuse counts 5, 8, 11, 16, 23, 32 and 40 were withheld. The simulator checks intermediate and final results. The measured objective is marker cycles.

## Matched calibration

The two-sample methods both see R=2 and 3 for each candidate. The timing baseline extends the line through those two totals. The interval rule starts from the total with matching parity and adds the measured launch interval per extra launch. At three samples the baseline fits a least-squares line using R=1, 2 and 3. The interval rule also pays for R=1, which it ignores. The two interval rows therefore have identical predictions. The methods share runs and have equal execution budgets within each pair. Only the interval method consumes the extra hardware statistic.

| CPU load | Samples | Method | Wrong / decisions | Mean absolute cycle error | Worst slowdown |
|---|---:|---|---:|---:|---:|
| Fixed | 2 | Two totals | 2 / 336 | 14.984 | 0.878% |
| Fixed | 2 | Interval | 0 / 336 | 0 | 0% |
| Fixed | 3 | Least squares | 0 / 336 | 0.466 | 0% |
| Fixed | 3 | Interval | 0 / 336 | 0 | 0% |
| Irregular | 2 | Two totals | 18 / 672 | 22,610.544 | 7.969% |
| Irregular | 2 | Interval | 21 / 672 | 29,196.139 | 10.771% |
| Irregular | 3 | Least squares | 11 / 672 | 16,061.608 | 7.969% |
| Irregular | 3 | Interval | 21 / 672 | 29,196.139 | 10.771% |

Only 81 fixed and 183 irregular choices had one fastest candidate. The first predicted minimum wins in global, precise, DMA order. Any actual minimum counts as correct. All 21 irregular interval errors chose a slower candidate when the two fastest alternatives tied. Mean absolute error covers all three predicted times. Worst slowdown divides excess cycles by the fastest measured time for that choice.

The [summary](summary.csv) charges initialization and readback once per profile per calibration budget, including shared measurements reused across DMA paces. These are modeled execution charges, not elapsed simulator time. The frozen policy flags **all** known irregular schedules for direct measurement. That costs another 153,088,712 charged cycles across the grid. It does not detect unfamiliar demand automatically. The table reports forced predictions before fallback. The interval advantage is limited to two fixed-load decisions against the two-total baseline. At three samples least squares matches its fixed-load choices and performs better under irregular demand.

## Reproduce

Run from the repository root with Python 3.10 or newer. Auditing replays the frozen forecasts and recomputes scores from stored measurements.

    python3 research/cal/blind.py audit results/cal/blind

To rerun with Verilator 5, use a fresh destination and preserve its freeze before scoring.

    bash research/cal/build.sh
    python3 research/cal/blind.py calibrate build/new-blind
    python3 research/cal/blind.py score build/new-blind
    python3 research/cal/blind.py audit build/new-blind
