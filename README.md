# Unified Memory Architecture

A five-stage RV32I-subset CPU and a four-warp SIMT GPU share 16 KiB of on-chip SRAM.
The comparison system divides the same capacity into two 8 KiB memories and moves data with DMA.
Both run on the AMD Kria KD240.

**Where does sharing help?** It avoids copies for short jobs. As data reuse grows, private ports can save enough contention to repay the copy.
For the complete optical demo, the KD240 ARM processor running NumPy is faster than either FPGA path.

## Papers and hardware downloads

[CAL v10 manuscript](papers/CAL-v10/IEEE-CAL-v10.pdf) · [LaTeX folder](papers/CAL-v10/) · [Overleaf ZIP](https://github.com/dragonlord1129/Unified-memory-architecture/releases/download/uma-cal-v10/IEEE-CAL-v10-Overleaf.zip) · [ESL manuscript](papers/ESL/IEEE-ESL.pdf) · [All drafts](papers/)

[Executed PYNQ notebook](results/cal/v9/CAL_v9.ipynb) · [Single-notebook KD240 kit](https://github.com/dragonlord1129/Unified-memory-architecture/releases/download/uma-cal-v9/KD240_CAL_v9.zip) · [Board measurements](results/cal/v9/) · [v10 data](results/cal/v10/) · [Replay guide](research/cal/v10/)

Across 4,080 three-phase RTL comparisons, the two-run joint-period line selected the faster design 99.78% of the time but located only 28 of 36 crossovers exactly. Target-matched anchors recovered all 36. The largest loss from a shifted boundary was 0.3271%. The separate PicoRV32 streaming system was tested in RTL simulation.

All 1,560 KD240 batches passed across 52 settings. Matching CPU phase and final buffer reproduced all timings on 1,632 fixed-service RTL decisions. The adjacent line missed 126 choices, including 27 with losses above 5%. Seeded grant stalls caused three matched misses in 102 tests.

At 68 centered-difference launches, DMA won by 25 cycles. Equalizing return-address setup changed that margin to 24 cycles and removed a 66-cycle prediction error. [Original](results/cal/v6/) · [Padded firmware and timing reports](results/cal/v8/)

## Repository structure

```text
.
├── rtl/                 Integrated SoC, SRAMs, DMA, cpu/ and gpu/
├── programs/            Firmware images and generator
├── tests/               Testbenches and UVM verification
├── fpga/pynq/           AXI wrapper, board builds and ARM baseline
│   ├── study/           Single FIR notebook and optical measurements
│   ├── dashboard/       Earlier native ARM dashboard
│   └── legacy/          Earlier multi-file demo helpers
├── research/            Experiment sources
│   ├── bank_study/      Arbitration, timing and memory sweeps
│   ├── stream/          Independent FIR jobs and DMA overlap
│   └── cal/             Dependent workloads and kd240/ build tools
├── results/cal/         Resident launch evidence
│   ├── v10/             Crossover intervals, timing and PicoRV32 evidence
│   ├── v9/              Adjacent baseline and combined KD240 run
│   ├── v8/              Firmware control, serial CPU, stalls and routed images
│   ├── v6/              Centered-difference KD240 runs and dual-port RTL tests
│   ├── v5/              Phase calibration, arbitration and KD240 replays
│   ├── blind/           Frozen forecasts and held-out RTL results
│   ├── revalidation/    Refactored hardware and optical driver measurements
│   ├── rtl/             Simulation grids, predictions and errors
│   ├── vivado/          Full-image utilization and routed reports
│   ├── kd240/           Expected outputs, measured trials and notebook
│   ├── evidence/        Regression and cross-simulator logs
│   └── provenance/      Historical RTL delta for the measured builds
├── papers/              CAL and ESL manuscripts, LaTeX and release links
├── docs/                Guides, module reference and ARM timings
├── report/              Architecture illustrations and earlier reports
└── .github/workflows/   Automated verification
```

## Dependent launches on the KD240

The [resident launch study](results/cal/) covers 7,928 RTL simulations and 11 dual images routed at 100 MHz.
On the physical KD240, 1,320 batches checked 675,840 output words.
The winner changed between 11 and 12 launches for mixed arithmetic, 19 and 20 for matrix, and 22 and 23 for paced matrix.
These firmware counts belong to a different experiment from the independent FIR jobs below.

[Timing and resources](results/cal/vivado/implementation.csv) · [Hardware trials](results/cal/kd240/capture/trials.csv) · [Measured gaps](results/cal/kd240/capture/gaps.csv) · [Executed notebook](results/cal/kd240/Executed.ipynb)

Audit the archived measurements without a board using `python3 research/cal/kd240/check_archive.py`.

## CPU phases and final buffers

[The phase study](results/cal/v5/) covers 28 conditions across four KD240 images. All 840 batches passed, including 430,080 checked output words. With 22 matrix launches, precise sharing led DMA by four cycles under alternating priority and trailed by 77,810 under CPU priority. [View the executed cells](results/cal/v5/KD240_Results.ipynb) or [reproduce the experiments](research/cal/v5/).

For periodic CPU demand, measure a whole CPU schedule and compare runs ending in the same output buffer. The timing-only rule reproduced every target time on the two- and three-phase grids. Across the fixed centered-difference grid, the odd pair took 0.788 s versus 7.140 s for direct RTL simulation. These are median host simulation times over five repetitions.

## Follow-up experiments

[Refactored hardware](results/cal/revalidation/) passed 100 MHz timing for all eleven standard images and the additional counter control. All 12 images passed 1,440 physical batches and verified 737,280 output words. All three adjacent crossovers reproduced, and the ten selected timing predictions matched exactly. [View the executed PYNQ notebook](results/cal/revalidation/KD240_Results.ipynb).

- [Previously unseen workloads](results/cal/blind/) added 864 short and 2,016 held-out RTL runs. With two calibration points the interval rule missed 0 of 336 fixed-load choices versus 2 for a line through two totals. With three points least squares matched the fixed-load accuracy and made fewer irregular-load mistakes, 11 versus 21 out of 672.
- [Counter overhead](results/cal/revalidation/) on one matched dual image was 123 LUTs and 146 FFs. All execution cycles and outputs matched across both KD240 builds.
- [Native frame processing](results/cal/revalidation/optical.md) grouped tiles that share input windows. Across 24 paired inputs, median UMA latency fell from 297.64 to 152.00 ms. Grouped overlapping DMA took 155.87 ms. ARM-only NumPy still won at 5.44 ms.

## Original optical receiver measurements

Each frame has 512 complex outputs from a 512-tap equalizer. The channel is synthetic.
The timings below come from the physical KD240. The FPGA notebook used PYNQ 3.0.1 and a 99.999 MHz PL clock.

| Execution path | Firmware markers (ms) | Full FPGA (ms) | Median frame (ms) | Timed frames |
|---|---:|---:|---:|---:|
| ARM NumPy, fixed point | — | — | **5.314** | 60 |
| ARM NumPy, floating point | — | — | 1.775 | 60 |
| Shared SRAM | 14.536 | 63.258 | 300.293 | 6 |
| Overlapping DMA | 18.448 | 67.170 | 304.045 | 6 |
| Serial DMA | 26.332 | 75.055 | 311.428 | 6 |

Shared SRAM reduces median frame latency by **1.23%** versus overlapping DMA.
About **79%** of its frame time falls outside the FPGA interval.
The host prepares 512 tiles, performs register I/O, polls for completion, reads counters and reconstructs the complex output.
The measurements do not isolate those host costs or establish statistical significance for the small difference.

The fixed-point ARM path is **56.5× faster** than the shared-memory notebook path.
It runs four integer convolutions and combines and rescales the results.
The integer output matches the FPGA SHA-256 digest across all timed frames.
Floating point uses a different numerical representation and is shown for context only.

Both timers start with prepared inputs and exclude channel generation and validation.
The FPGA frame timer includes packing and reconstruction, but excludes overlay programming.
The CPU measurements used five warmups per implementation and NumPy 1.26.4 on the same board in a separate session.
They measure repeated execution of the same frame. No FPGA is needed for this baseline.

[ARM timings](docs/arm_baseline.json) · [FPGA frame metrics](fpga/pynq/study/figures/frame_metrics.csv) · [Output hashes](fpga/pynq/study/figures/hardware_evidence.csv)

## Where the winner changes

With four independent FIR jobs and a concurrent CPU checksum, shared memory wins by 39 cycles at 26 launches per job.
Overlapping DMA wins by 29 cycles at 27. All 20 paired measurements agreed with RTL.
This comparison counts on-chip firmware cycles. The optical frame above uses a different schedule.

![Measured DMA minus shared cycles at the FIR crossover](fpga/pynq/study/figures/02-crossover.png)

## Reproduce the measurements

Run the [ARM baseline](fpga/pynq/arm_baseline.py) in the KD240 Python environment with NumPy installed.

```sh
python3 fpga/pynq/arm_baseline.py
```

For the FPGA demo, use a full Git clone on the host and restore the original board-tested files.

```sh
python3 fpga/pynq/restore_demo.py
```

The script verifies both bitstream and hardware-description pairs against pinned digests.
It reads the files from commit `34a24d0` and refuses to overwrite a mismatch.
A shallow clone needs the history containing that commit.

1. Copy the [notebook](fpga/pynq/study/FIR_Comparison.ipynb), dual.bit, dual.hwh, optical.bit and optical.hwh from the study directory into one writable KD240 Jupyter folder.
2. Stop other FPGA clients. Running the notebook replaces the current FPGA configuration.
3. Select the PYNQ kernel and **Run All**. Save new captures separately to preserve the reference data.

The original optical and FIR overlays predate the wrapper refactor. The [new hardware checks](results/cal/revalidation/) cover the separate resident-launch design.
Historical standalone timing sweeps in the documentation cover separate builds.

## Test the RTL

Use Python 3, Make, Icarus Verilog, Verilator 5 and a C++ compiler.

```sh
make lint test research-memory-test
make stream-demo
python3 fpga/pynq/test.py
python3 fpga/pynq/test.py --dual
python3 fpga/pynq/test.py --optical
```

The [AXI wrapper](fpga/pynq/uma_axi.sv) selects firmware banks, supplies the optical initialization stores and captures counters.
Standalone [SoC](rtl/uma_soc.sv) builds use the integrated CPU without optical data substitution.

## Documentation

- [Project handoff and experiment map](docs/handoff.md)
- [Architecture articles](docs/articles/) and [project poster](report/poster/NRNA-UMA.pdf)
- [Optional board setup tools](fpga/pynq/setup/)

- [Board results, timing boundaries and earlier experiments](docs/hardware.md)
- [Architecture, programs, waveforms and verification](docs/architecture.md)
- [RTL module reference](docs/modules.md)
- [FPGA build instructions and AXI registers](fpga/pynq/README.md)
- [Illustrated walkthrough](report/architecture/README.md)
