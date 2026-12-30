# Centered-difference hardware and independent-port RTL

Use Python 3.10 or newer with assertions enabled. Run these checks at the repository or evidence archive root.

    python3 -B research/cal/v6/audit.py
    python3 -B research/cal/v6/periodic.py
    python3 -B research/cal/v6/periodic.py --extra
    python3 -B research/cal/v6/score.py
    python3 -B research/cal/v6/score.py --extra
    python3 -B research/cal/v6/cost.py
    python3 -B research/cal/v6/gaps.py build/plots

The final command needs Matplotlib. Baseline methods, forecast locks, schedules and direct DMA runs are documented in ../v5/README.md. The firmware name flux denotes the centered-difference kernel.

## What was measured

The original precise shared mode and split DMA run four 80-word jobs under fixed demand, two checksum blocks per launch, four-cycle grant spacing and two-cycle DMA read spacing. The hardware kit contains three two-command images for counts (1,2), (3,67), (68,69). The serial outputs of 320 words and 13 status/counter reads per command are checked against reference words and static RTL expectations. Raw JSONL records store the word digest after comparison. The gap is DMA minus shared cycles. The executed notebook computes both predictions from the measured calibration. Each image has 30 rounds, each with four shuffled commands. Only the complete campaign is counted. The two-image bring-up run is excluded. Host setup, AXI readback and bitstream download are outside the marker interval.

The routed reports, checks, signed-off clock and image hashes are under results/cal/v6. Vivado reports DSP pipeline advisories and a no-routable-load warning. Check all rows of implementation.csv and the DRC detail. The independent-port RTL below is a separate simulation experiment.

## Independent-port simulation

The script dual.py generates the dual-port bank array from the base shared SRAM. It gives each requester its own cooldown and data register. A simultaneous same-word access is serialized. The original capacity, address mapping, processor, software and DMA runs remain unchanged. Mode 1 in these new CSVs denotes this variant. The gap field remains the baseline parameter g. Minimum spacing is g+2 cycles or g+3 in slow/ with --extra. The latter is an exploratory sensitivity test added after the equal-spacing run. Both compare directly against D. The extra cycle applies only to shared ports.

To regenerate, work in a disposable copy with Verilator 5.020, a C++ compiler and make. Move the two archived periodic.csv files out of results/cal/v6 and results/cal/v6/slow in the copy first. The periodic scorer reuses these files when present. The following commands overwrite regenerated calibration and target tables in that copy.

    python3 -B research/cal/v6/dual.py
    python3 -B research/cal/v6/periodic.py
    python3 -B research/cal/v6/dual.py --extra
    python3 -B research/cal/v6/periodic.py --extra

The first three centered-difference calibration counts and all seven targets use the original software oracle. The original periodic schedules use six kernels. Each spacing variant adds 243 + 567 + 672 simulations. For the shuffled paired wall-clock benchmark, precompile the baseline designs with bash research/cal/build.sh and run python3 -B research/cal/v6/cost.py build/new-cost in a fresh output directory. Wall-clock times depend on host load and toolchain.

## Rebuilding the board kit

Use a fresh engineering checkout with these v6 scripts, Vivado 2025.2 on PATH and the baseline Verilator models compiled. In the copy, retain a backup of the original measurement directory before regenerating reports.

    for tag in cal12 cross3_67 cross68_69; do
        bash research/cal/v6/build.sh "$tag" || exit 1
        bash research/cal/v6/preflight.sh "$tag" || exit 1
    done
    python3 -B research/cal/v6/kit.py

Run the notebook from build/v6/board on a KD240 with PYNQ 3.0.1. This replaces the active FPGA configuration. Raw captures use a fresh directory each time. To audit a matching capture, pass its extracted folder to audit.py. The archived audit requires the exact matching manifest and reference files. Different builds can change image hashes.
