# KD240 hardware study and live demo

See the [ARM comparison](../README.md) for the CPU-only baseline and host overhead.

[Executed Jupyter notebook](../fpga/pynq/study/FIR_Comparison.ipynb) · [Overlay files](../fpga/pynq/study/) · [Build and register guide](../fpga/pynq/README.md) · [Raw measurements](../fpga/pynq/study/figures/measurements.json) · [Thirteen figures in PDF and PNG](../fpga/pynq/study/figures/)

Run `python3 fpga/pynq/restore_demo.py` from the repository root in a full clone first. Copy `FIR_Comparison.ipynb`, `dual.bit`, `dual.hwh`, `optical.bit` and `optical.hwh` into one directory on the KD240. Use the Kria PYNQ Jupyter kernel and select **Run All**. This replaces the current FPGA configuration. All imports and experiment code are in the notebook. The tested environment used Ubuntu 22.04, PYNQ 3.0.1 and PL0 at 99.999 MHz.

### Run the live hardware dashboard

The [single notebook](../fpga/pynq/study/FIR_Comparison.ipynb) contains all Python code, beginning with the imports and device discovery. Upload the notebook and its four adjacent hardware files to the same Jupyter folder. Stop any other FPGA client first. Open JupyterLab on the board at port 9090, select **Run All**, then scroll to **18 · Launch and verify the dashboard**. No helper scripts, compiler or separate web server are required.

- **26 launches** and **27 launches** select resident firmware banks. **Auto play** alternates every two seconds. The sample selector changes the plotted FIR job.
- **Run optical FIR on all three** pauses playback, loads the optical overlay, measures nine frames, saves the results and reloads the crossover overlay. It verifies both launch settings before returning control.
- **Save Notebook** preserves the cell outputs. GitHub displays the static results. A live PYNQ kernel is required for the buttons.

The final cell exercises the optical control automatically. These medians use three repetitions per architecture on the KD240. Each repetition reconstructs 512 complex outputs. The six-frame study below uses the same timing boundaries with a separate audit frame.

| Architecture | Median ms | Complex kSa/s | FPS | Correct | Bit errors | EVM |
|---|---:|---:|---:|---:|---:|---:|
| UMA | 299.121 | 1.712 | 3.343 | 512/512 | 0/512 | 1.7974% |
| Serial DMA | 312.445 | 1.639 | 3.201 | 512/512 | 0/512 | 1.7974% |
| Overlap DMA | 302.875 | 1.690 | 3.302 | 512/512 | 0/512 | 1.7974% |

[Live trial records](../fpga/pynq/study/figures/live_results.json) · [Live metrics](../fpga/pynq/study/figures/live_metrics.csv) · [512 complex samples](../fpga/pynq/study/figures/optical_samples.csv)

![Live dashboard latency and frame rates](../fpga/pynq/study/figures/12-live-performance.png)

![QPSK constellation before and after FIR compensation](../fpga/pynq/study/figures/13-live-recovery.png)

The [earlier native ARM dashboard](../fpga/pynq/dashboard/README.md) is archived separately. Its host timing reflects a different driver. Keep that server stopped when using the notebook.

### The crossover

The dashboard at the end switches between 26 and 27 GPU launches per job with one register write per system. Both systems remain resident. Each switch measures both systems and checks all 512 final words per design. **Auto play** repeats the comparison every two seconds.

| Launches per job | UMA cycles | Overlapping DMA cycles | Predicted DMA − UMA | Measured DMA − UMA |
|---:|---:|---:|---:|---:|
| 26 | 75,799 | 75,838 | +39 | +39 |
| 27 | 78,715 | 78,686 | −29 | −29 |

All 20 comparisons agreed with RTL and the calibrated model. The median for both runs and readback was 2.745 ms, excluding browser rendering. This boundary applies to four independent FIR jobs with a concurrent CPU checksum and input reuse.

![Signed DMA minus UMA cycle lead at the reuse boundary](../fpga/pynq/study/figures/02-crossover.png)

### Optical receiver case study

The baseline produces 512 real outputs from four-tap ramps. The application reconstructs 512 **complex** samples using a **512-tap** chromatic dispersion equalizer. The input is simulated 32 GBd QPSK after 800 km of dispersive fiber. The FPGA executes 512 four-job batches per frame. ARM software prepares the data and sums the integer partials. The waveform is synthetic and the board measurements are physical.

#### What runs on the FPGA?

The [SoC](../rtl/uma_soc.sv) instantiates this repository’s RISC-V pipeline, SIMT GPU and SRAM. The [AXI wrapper](../fpga/pynq/uma_axi.sv) lets the ARM supply samples and weights, start a batch and read the captured hardware results. The [RISC-V firmware](../research/stream/measure.py) schedules the jobs. The [GPU program](../research/firmware.py) loads the operands, multiplies and accumulates four taps per real output, then writes the result. The UMA path shares SRAM. The split path uses [the copy engine](../rtl/copy_dma.sv) under serial or overlapping scheduling.

Each 512-sample complex frame uses **512 hardware batches, 2,048 GPU launches and 1,048,576 real products**. In the notebook, the ARM packs tiles, combines the four real products for complex arithmetic, sums across tap groups in 64-bit integers and rescales the result. NumPy convolution checks the output independently. This is a hardware-assisted receiver with host accumulation.

[Hardware evidence for 21 frames](../fpga/pynq/study/figures/hardware_evidence.csv) · [Performance data](../fpga/pynq/study/figures/frame_metrics.csv)

#### PYNQ notebook performance

| Schedule | Marker ms | Full FPGA ms | End-to-end ms | End-to-end FPS | Complex kSa/s | GPU busy | DMA overlap |
|---|---:|---:|---:|---:|---:|---:|---:|
| UMA | 14.536 | 63.258 | 300.293 | 3.330 | 1.705 | 98.06% | N/A |
| Serial DMA | 26.332 | 75.055 | 311.428 | 3.211 | 1.644 | 54.13% | 0.00% |
| Overlap DMA | 18.448 | 67.170 | 304.045 | 3.289 | 1.684 | 80.04% | 77.79% |

One frame contains 512 valid complex samples. End-to-end FPS is 1,000 divided by the median frame time in ms over six timed frames, including ARM packing, AXI I/O, polling, counter reads, and reconstruction. FPGA programming, channel generation and reference validation are outside that timer. Marker time sums the 512 firmware intervals. Full FPGA time also counts RISC-V setup and result collection. Neither on-chip interval includes gaps between batches.

![Optical frame rates under two timing boundaries](../fpga/pynq/study/figures/10-fps.png)

![Latency breakdown and speedup over serial DMA](../fpga/pynq/study/figures/11-breakdown.png)

#### Four-tap baseline

| Schedule | Cycles | Marker µs | Mword/s | Marker FPS | Useful words/cycle |
|---|---:|---:|---:|---:|---:|
| UMA | 2,839 | 28.390 | 18.034 | 35,223.3 | 0.1803 |
| Serial DMA | 5,143 | 51.431 | 9.955 | 19,443.7 | 0.0996 |
| Overlap DMA | 3,603 | 36.030 | 14.210 | 27,754.4 | 0.1421 |

The baseline counts one four-job ramp batch as 512 real words. Its marker FPS excludes input preparation and readback. The workload differs from both the reuse experiment and the optical frame. Efficiency is work per cycle. No power measurements were taken.

#### Optical accuracy

All three schedules matched all 262,144 real partial sums in an audit frame and every complex output in each timed frame. RMS error vector magnitude fell from 139.281% to 1.797% with the fixed-point implementation. The floating-point reference reached 0.357%. The receiver made zero bit errors in this 512-bit noiseless test. This sample does not establish a field bit-error rate.

![Dispersed, floating-point and KD240 constellations](../fpga/pynq/study/figures/05-constellations.png)

For the optical filtering background see S. J. Savory, [Digital filters for coherent optical receivers](https://doi.org/10.1364/OE.16.000804), *Optics Express* 16, 804–817 (2008).

## Overlapping DMA and the reuse crossover

[Verified results and IEEE ESL paragraph](../results/stream/k24_100/results.md) · [Measurements](../results/stream/k24_100/summary.csv)

At 100 MHz, maximum-delay post-route simulation verified all 1,536 FIR outputs with zero reported timing violations. Global UMA took 28.39 µs, serial DMA 51.43 µs and overlapping DMA 36.03 µs. These intervals exclude initialization and final validation.

[Optimized K24 FIR implementation](../results/stream/k24_100/README.md) · [Previous 25 MHz study](../results/stream/k24/results.md)

All three optimized FIR routes meet the 100 MHz internal clock. The integrated GPU implements the six ALU operations selected by the instruction decoder and uses one DSP per lane. The standalone full ALU retains division.

[Stream study and FPGA demo](../research/stream/README.md) · [Timing figure](../results/stream/crossover.png) · [Independent batch predictions](../results/stream/transfer.csv)

Four FIR-128 jobs take 5,143 cycles with serial DMA, 3,603 with double buffering and 2,839 with Global UMA. With 96 additional CPU scratch reads per launch, the first split-memory win occurs at 27 launches per resident job. These are matched RTL batches using optional launch offsets. The older single-buffer results and routed timings below use the original launch interface.

## Matched RTL benchmarks

Sharing SRAM saved **1,602 execution cycles** on a 16 × 16 matrix multiplication. The CPU and GPU used the same buffers, so the system avoided copying inputs to the GPU and copying results back. Reusing those buffers for 32 launches saved the same 1,602 cycles across the batch. The speedup fell from **1.375× to 1.012×** as computation took up more of the run.

![Global UMA speedup over serialized Split+DMA for five workloads, measured over execution and over the full run](../results/benchmarks/uma-vs-dma.png)

Each cell below gives **execution / end-to-end cycles**. Execution includes launch, status polling and any required transfers. The full run also includes CPU initialization and verified readback. Speedup divides serialized Split+DMA cycles by Global UMA cycles for the same interval.

| Workload | Global UMA | Split+DMA | Speedup |
|---|---:|---:|---:|
| 16 × 16 matrix, 1 launch | 4,267 / 16,578 | 5,869 / 18,180 | 1.375× / 1.097× |
| 16 × 16 matrix, 32 launches | 136,611 / 148,922 | 138,213 / 150,524 | 1.012× / 1.011× |
| Four-tap FIR, 512 outputs | 2,783 / 20,818 | 4,911 / 22,946 | 1.765× / 1.102× |
| 3 × 3 cross-correlation, 512 outputs | 5,842 / 25,203 | 8,173 / 27,534 | 1.399× / 1.092× |
| Stride-2, 512 updates | 1,054 / 30,258 | 6,233 / 35,437 | 5.914× / 1.171× |

Global grants one requester at a time. Precise can grant CPU and GPU requests together when they touch different banks. Both took the same time on the status-only cases above. With four mixed operations per poll, the 512-output FIR took 2,956 cycles on Precise and 2,854 on Global.

[22 paired comparisons](../results/benchmarks/comparison.csv) · [66 measured runs](../results/benchmarks/cycles.csv) · [1,083 checked cases](../results/benchmarks/full.csv). These datasets overlap.

## Kria K24 timing and readback

All four routed 100 MHz builds passed maximum-delay SDF simulation in Vivado 2025.2. Each verified **16 of 16 addition results with zero timing violations**. The cycle counts below span the firmware markers for this addition test. Follow a mode name to inspect its verdict.

| 100 MHz route | LUTs | BRAM tiles | Setup slack (ns) | Hold slack (ns) | Cycles |
|---|---:|---:|---:|---:|---:|
| [Global UMA](../results/verification/uma_100mhz.txt) | 10,295 | 8 | +3.355 | +0.013 | 60 |
| [Precise UMA](../results/verification/precise_100mhz.txt) | 10,383 | 8 | +3.691 | +0.011 | 60 |
| [Split+DMA, automatic](../results/verification/dma_100mhz.txt) | 12,391 | 2 | +2.860 | +0.014 | 219 |
| [Split+DMA, forced BRAM](../results/verification/split_sram_bram_100mhz.txt) | 10,798 | 10 | +3.626 | +0.012 | 219 |

Precise used **88 more LUTs** than Global. The forced-BRAM DMA route used 1,593 fewer LUTs and eight more BRAM tiles than automatic mapping. Placement also differed. Earlier automatic placements produced unknown data despite clean timing checks, so the passing result applies to the tested placement and workload.

Precise also passed [readback at 6.330 ns](../results/verification/precise_6330ps.txt) (**157.978 MHz**, +0.021 ns setup slack). The two faster [sweep points](../results/verification/sweep.csv) failed static timing. These are internal-clock and post-route simulation results. This standalone timing sweep used simulation. The separate AXI overlays above ran on a physical KD240.

[Matched route measurements](../results/verification/k24.csv) cover the revised experimental builds, including reset inference and placement changes. These numbers describe the archived builds. The older studies below use different builds or polling policies.
