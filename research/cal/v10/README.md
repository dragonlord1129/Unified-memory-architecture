# CAL v10 reproduction

Use the repository root and Python 3.11+ with assertions enabled. First run `bash research/cal/v10/replay.sh` to recompute the scores and verify archived outputs. No board, synthesis tools or network access are needed for this replay.

## Fresh simulation

1. Use Verilator 5.020, GNU make and a C++ compiler. Run `bash research/cal/build.sh` to build the 16 alternating-priority models. This step is excluded from the wall-clock results. For a full rebuild of both policies use [v9](../v9/) instead.
2. Run `python3 -B research/cal/v10/wall.py --run build/v10-local.csv` on an idle machine. Choose an unused CSV name. This performs five randomized rounds with six workers. Timing covers firmware and oracle generation, process startup, RTL execution, output and transfer checks, file I/O and ranking. It excludes the subsequent archive reconciliation. Timing varies with host load. Only the original two alternating-priority grids enter this benchmark.
3. Run `python3 -B research/cal/v10/dense.py --run` to simulate the 76 omitted counts between 9 and 93 for every original three-phase alternating-priority profile. Reuse the original nine target counts and the same calibration. The 7,296 additional simulations are outside the timed comparison. The scorer counts changes in the fastest family between consecutive integer counts, with shared winning exact ties. Only new decisions enter the new-miss count.
4. Run `bash research/cal/v10/pico/run.sh` for the separate [streaming system](pico/protocol.md). This fetches unmodified PicoRV32 RTL from YosysHQ at a pinned revision and verifies its SHA-256 before building. The upstream ISC notice is in that source. Offline, place the same file in build/v10/pico/picorv32.v first. No external RTL is needed to re-score the CSV. Verilator runs 1,944 batches. The shared timings are reused across copy rates. The driver checks every final word, CPU checksum, launch count and transfer volume.
5. Run the [single KD240 notebook](../../../results/cal/v9/CAL_v9.ipynb) only to repeat the physical experiments. Extract the [complete kit](https://github.com/dragonlord1129/Unified-memory-architecture/releases/download/uma-cal-v9/KD240_CAL_v9.zip) on an idle board. Run All replaces the active overlay. No PicoRV32 or serial-CPU hardware is implied. V10 reuses the verified physical campaigns. The notebook's last host table covers the v9 baseline only.

## Reading the results

The [pair comparison](pairs.md) and [one-point diagnostic](diagnostic.md) give the formulas and evaluation rules. Costs and cycle counts include all jobs in a batch. Decisions across launch counts share calibrations. The dense grid overlaps earlier targets and should not be added to them. Fixed-service results depend on the tested conditions. One extra observation cannot verify future demand.

See [measurements](../../../results/cal/v10/), [original arbitration data](../../../results/cal/v5/), [centered-difference crossover](../../../results/cal/v6/), [firmware control and stalls](../../../results/cal/v8/) and [combined board captures](../../../results/cal/v9/). For the three figures run `python3 -B research/cal/v9/figures.py build/v10/figures` with Matplotlib.

## Integer crossover test

Run `python3 -B research/cal/v10/intervals.py` to verify Eq. (5). For each residue, a strict inequality a + kb < 0 yields k ≤ floor((-a-1)/b) for positive b, k ≥ floor(a/(-b))+1 for negative b, and either every k or no k for b = 0. Intersect the two candidate bounds with the requested range. The script constructs all intervals before loading new comparison data. It checks signed integer rounding and compares each predicted winner to the RTL records.

## Same calibration budget

The retrospective control in equal_budget.py fits an ordinary least-squares line to counts 2 through 8 separately for each of G, P and D. This uses exactly the same seven calibration records per design as the joint anchors. It scores all 4,080 choices without using target measurements to fit the lines. Predictions are scaled by 28 for exact integer comparisons. This differs from the legacy least-squares fit on 3 through L+2. Run python3 -B research/cal/v10/equal_budget.py to replay the additional comparison.
