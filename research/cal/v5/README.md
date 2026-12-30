# Arbitration and schedule calibration

[Measured archive](../../../results/cal/v5/) · [Executed hardware notebook](../../../results/cal/v5/KD240_Results.ipynb) · [Base RTL](../../../rtl/)

The four-image KD240 run passed 840 batches across 28 conditions at 99.999 MHz. Each batch checked 512 output words plus 13 status and counter words. Changing the arbiter reversed the winning memory family at both matrix counts and both sharpening counts. The new centered-difference kernel was evaluated separately in RTL.

## Reproduce the results offline

Run from the evidence archive root with Python 3.10 or newer. Keep assertions enabled. The results directory is included. Work on a copy if you want to preserve every original file.

    python3 -B research/cal/v5/legacy.py
    python3 -B research/cal/v5/score.py
    python3 -B research/cal/v5/physical.py
    python3 -B research/cal/v5/odd_score.py
    python3 -B research/cal/v5/near.py audit
    python3 -B research/cal/v5/wall.py
    python3 -B research/cal/v5/wall_periodic.py
    python3 -B research/cal/v5/figures.py figures

Only the last command requires Matplotlib. The figures script generates reversal, cost and signed-gap plots. All captured words were checked at runtime. Offline checks compare the stored word digests against regenerated expected bytes.

## Data and definitions

- The original RTL snapshot is https://github.com/dragonlord1129/Unified-memory-architecture/tree/d38f1c7827855e95fb5c2ed03559b6a51fbde8a0 . This package includes the additional experimental code, inputs and records. No upload is required.
- The alternating and three-phase baseline files are in results/cal/rtl. The matched CPU-priority repeat is results/cal/v5/priority.csv. In the baseline and new RTL data the gap and pace columns are extra cooldown cycles above a two-cycle minimum. Architecture IDs 0, 1 and 2 mean global sharing, precise sharing and DMA.
- legacy.py pairs 816 architecture decisions and computes 119 strict sign changes. Relative loss on a reversal is the absolute new gap divided by the fastest new time. This compares memory families, taking the faster of the two shared designs in each policy. The reported 14.31 percent median is conditional on changing winner. breakeven.csv charges for the full anchor set even when considering one target.
- study.py implements modular vertical filters on two 16-column tiles. pixels.txt is the exact quantized test input. extract.py records how the vector was obtained from SciPy 1.11.4, grayscale face rows 440 through 471 and columns 650 through 665, using integer division by 16. Data source https://docs.scipy.org/doc/scipy/reference/generated/scipy.datasets.face.html . Height eight uses the first half of the crop. CPU checksums are computed from an immutable copy of the input during each launch.
- experiment.py generates the short profiles and freezes 12 methods before collecting targets. The freeze manifest digest is 50cee4aeafdecb53d024bed885f668919e01056639ccd3745a00093b19f8b201. This is a local integrity record. It is not a third-party timestamp. The static CPU-first checks for the image overlay are four extra runs, separate from the 14,688 prospective runs.
- For the nonperiodic cohorts the nominal full method uses a two-launch reference period. The explicit two, three and six methods are candidate guesses. The guard and strict methods use only calibration residuals to choose between two and six. short.csv includes R=2 through 10. The guard charges only the six observations it uses if its first check passes and all eight counts 3 through 10 otherwise. Direct fallback pays for all three candidates at a target. Per-method costs charge each profile independently and include initialization and verification. Shared RTL runs are reused across DMA speeds when collecting data.
- In summary.csv miss, loss and worst_pct are after fallback. raw_miss, max_time_err and mean_gap_err are before fallback. The unnecessary column counts direct checks that would already have selected a fastest design. aggregate_ratio divides total direct grid cycles by calibration plus fallback cycles. Median ratios summarize the same comparison within each profile. The all and nonperiodic groups overlap other rows and must not be added to them.
- implementation.csv covers the four kit images. routed holds the two new designs' Vivado reports, expected values and AXI checks. The original temporary Vivado project directories expired after the builds. The design manifests, routed reports and bitstreams survived. The generated inputs were recreated, matched to the design manifests, and all 20 AXI conditions passed again. The regenerated files are not presented as a byte-level archive of the original synthesis inputs.
- capture contains one complete four-image campaign. The earlier partial runs are excluded. Notebook paths were made portable. Host names were removed from the routed reports. Use physical.py without arguments for offline verification. For fresh captures use check_capture.py in the hardware kit so earlier observations are preserved.

## New kernel and wall time

The [primary snapshot](https://github.com/dragonlord1129/Unified-memory-architecture/tree/2ba695e0abb0e706d8e9b62266f7f67871463bf1/results/cal/v5/odd) precedes the 2,268 long simulations. The [secondary snapshot](https://github.com/dragonlord1129/Unified-memory-architecture/tree/0fad378850482ee6f2595fba903cfc4f21a60e31/results/cal/v5/odd/near) precedes the 211 targeted crossover runs. Its design followed the primary results. Keep the two sets separate. odd_score.py also recomputes the retrospective results from results/cal/blind.

For the odd-pair replay in a fresh built copy, move only results/cal/v5/odd aside first. Run odd.py freeze, odd.py target, odd_score.py save, near.py freeze and near.py target in that order using python3 -B and the research/cal/v5 paths. The plain audit commands above need no simulator.

The wall scripts report archived times by default. After building, pass wall.py a new output directory and wall_periodic.py a new CSV path to repeat the timed sweeps. Both use six workers, precompiled Verilator executables, fresh worker pools and five shuffled rounds. The first uses 54 fixed profiles and seven counts. The other uses 48 profiles per period across the original six kernels, under alternating arbitration. Each strategy includes firmware generation, independent output references, simulator execution, checks, CSV reads and writes, and selecting the fastest architecture. Timing excludes archive comparison and compilation. The wall measurements reuse common shared runs across DMA spacings. Do not interpret these as embedded application speedups.

## Optional RTL replay

The original run used Linux, Verilator 5.020, GNU make and a C++ compiler. Run the commands below in a separate, disposable extract. First rename results/cal/v5 to a spare location and create a new empty results/cal/v5 directory. The calibrate and test commands intentionally refuse to overwrite existing datasets.

    bash research/cal/build.sh
    python3 -B research/cal/v5/experiment.py calibrate
    python3 -B research/cal/v5/experiment.py freeze
    python3 -B research/cal/v5/experiment.py test
    python3 -B research/cal/v5/static_check.py
    python3 -B research/cal/v5/priority.py "$PWD" results/cal/v5/priority.csv
    python3 -B research/cal/v5/legacy.py
    python3 -B research/cal/v5/score.py

The generated AXI variant latches the top two command bits at batch start. Bit 7 selects global sharing and bit 6 CPU priority. In the split instance both bits must be zero. CPU priority changes only the 4096-word shared memory. The 2048-word device memory always uses the unchanged arbiter. The independent static tests compile those choices as constants.

## Hardware build

With the matching KD240 board definitions, set VIVADO to the Vivado 2025.2 executable. Run each design serially with the archived data available.

    bash research/cal/v5/build.sh matrix
    bash research/cal/v5/preflight.sh matrix
    bash research/cal/v5/build.sh image
    bash research/cal/v5/preflight.sh image
    python3 -B research/cal/v5/notebook.py matrix image

The last command packages the two newly built overlays under build/v5/board and writes implementation.csv and routed evidence under build/v5/rebuilt_reports. Build the earlier FIR pair with the kd240 revalidation flow and pass fir_cal fir_long matrix image to notebook.py for the four-overlay kit. Raw bitstreams are excluded from Git. Do not mix new bitstreams with the archived manifest. Firmware, counter values and bitstreams must match.
