# CAL v9 reproduction

Run these commands from the repository root with Python 3.11+ and assertions enabled.

- `python3 -B research/cal/v9/verify.py` reconstructs both predictors from saved batch times, verifies the 1,632-row file and checks exact matched timing for G, P and D. For a fresh build use `bash research/cal/v9/rebuild.sh` with Verilator, make and a C++ toolchain. The script compares 5,376 simulated records against the originals, including counters and output checks.
- `bash research/cal/v8/replay.sh` checks the terminal control, processor and service variants, timing reports and original padded captures. See [v8](../v8/) for full instructions.
- `python3 -B research/cal/v9/board_audit.py` checks all ten new hardware logs against previous captures including firmware hashes, counters and word digests. Host latency is excluded.
- `python3 -B research/cal/v9/figures.py papers/CAL-v9/figures` regenerates the paper plots with Matplotlib.

## KD240

Download the [kit](https://github.com/dragonlord1129/Unified-memory-architecture/releases/download/uma-cal-v9/KD240_CAL_v9.zip) and extract it on the board. Open CAL_v9.ipynb beside the v5, v6 and v8 folders. Saved outputs are available without execution. Restart and Run All on an idle KD240 reprograms the FPGA ten times, verifies 52 conditions and saves a fresh capture directory. The last cell shows saved host simulation statistics.

To recreate the unexecuted notebook, extract the kit into build/v9/kit and run `python3 -B research/cal/v9/notebook.py`. Alternatively, kit.py takes the original phase, crossover and control kit directories in that order and verifies their files against archived manifests.

## Calibration budgets

Each candidate is calibrated separately. Adjacent uses 2 and 3 launches. Matched totals use counts 2 through L+2 for a sweep or the distinct counts among 2, q and L+2 for one target. The matched counter drops count 2. CPU-period variants substitute p for L. The two-point comparison demonstrates sensitivity to sampling. Table 3 and the equal-cost pairs in Section 4.3 address budget fairness. No new FPGA design was needed for the timing-only baseline.
