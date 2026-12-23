# Unified Memory Architecture

The five-stage RV32I-subset pipeline in `rtl/cpu` and four-warp SIMT GPU in `rtl/gpu` share a single 16 KiB SRAM. The integration uses local copies of the Pipeline Core and GPU RTL. The SoC has one clock and an active-high reset. CPU and GPU instruction images are separate parameters on `uma_soc`. The default pair runs matrix addition.

## KD240 hardware study and live demo

[Executed Jupyter notebook](fpga/pynq/study/FIR_Comparison.ipynb) · [Overlay files](fpga/pynq/study/) · [Build and register guide](fpga/pynq/README.md) · [Raw measurements](fpga/pynq/study/figures/measurements.json) · [Thirteen figures in PDF and PNG](fpga/pynq/study/figures/)

Copy `FIR_Comparison.ipynb`, `dual.bit`, `dual.hwh`, `optical.bit` and `optical.hwh` into one directory on the KD240. Use the Kria PYNQ Jupyter kernel and select **Run All**. This replaces the current FPGA configuration. All imports and experiment code are in the notebook. The tested environment used Ubuntu 22.04, PYNQ 3.0.1 and PL0 at 99.999 MHz.

### Run the live hardware dashboard

The [single notebook](fpga/pynq/study/FIR_Comparison.ipynb) contains all Python code, beginning with the imports and device discovery. Upload the notebook and its four adjacent hardware files to the same Jupyter folder. Stop any other FPGA client first. Open JupyterLab on the board at port 9090, select **Run All**, then scroll to **18 · Launch and verify the dashboard**. No helper scripts, compiler or separate web server are required.

- **26 launches** and **27 launches** select resident firmware banks. **Auto play** alternates every two seconds. The sample selector changes the plotted FIR job.
- **Run optical FIR on all three** pauses playback, loads the optical overlay, measures nine frames, saves the results and reloads the crossover overlay. It verifies both launch settings before returning control.
- **Save Notebook** preserves the cell outputs. GitHub displays the static results. A live PYNQ kernel is required for the buttons.

The final cell exercises the optical control automatically. These medians use three repetitions per architecture on the KD240. Each repetition reconstructs 512 complex outputs. The six-frame study below uses the same timing boundaries with a separate audit frame.

| Architecture | Median ms | Complex kSa/s | FPS | Correct | Bit errors | EVM |
|---|---:|---:|---:|---:|---:|---:|
| UMA | 299.121 | 1.712 | 3.343 | 512/512 | 0/512 | 1.7974% |
| Serial DMA | 312.445 | 1.639 | 3.201 | 512/512 | 0/512 | 1.7974% |
| Overlap DMA | 302.875 | 1.690 | 3.302 | 512/512 | 0/512 | 1.7974% |

[Live trial records](fpga/pynq/study/figures/live_results.json) · [Live metrics](fpga/pynq/study/figures/live_metrics.csv) · [512 complex samples](fpga/pynq/study/figures/optical_samples.csv)

![Live dashboard latency and frame rates](fpga/pynq/study/figures/12-live-performance.png)

![QPSK constellation before and after FIR compensation](fpga/pynq/study/figures/13-live-recovery.png)

The [earlier native ARM dashboard](fpga/pynq/dashboard/README.md) is archived separately. Its host timing reflects a different driver. Keep that server stopped when using the notebook.

### The crossover

The dashboard at the end switches between 26 and 27 GPU launches per job with one register write per system. Both systems remain resident. Each switch measures both systems and checks all 512 final words per design. **Auto play** repeats the comparison every two seconds.

| Launches per job | UMA cycles | Overlapping DMA cycles | Predicted DMA − UMA | Measured DMA − UMA |
|---:|---:|---:|---:|---:|
| 26 | 75,799 | 75,838 | +39 | +39 |
| 27 | 78,715 | 78,686 | −29 | −29 |

All 20 comparisons agreed with RTL and the calibrated model. The median for both runs and readback was 2.745 ms, excluding browser rendering. This boundary applies to four independent FIR jobs with a concurrent CPU checksum and input reuse.

![Signed DMA minus UMA cycle lead at the reuse boundary](fpga/pynq/study/figures/02-crossover.png)

### Optical receiver case study

The baseline produces 512 real outputs from four-tap ramps. The application reconstructs 512 **complex** samples using a **512-tap** chromatic dispersion equalizer. The input is simulated 32 GBd QPSK after 800 km of dispersive fiber. The FPGA executes 512 four-job batches per frame. ARM software prepares the data and sums the integer partials. The waveform is synthetic and the board measurements are physical.

#### What runs on the FPGA?

The [SoC](rtl/uma_soc.sv) instantiates this repository’s RISC-V pipeline, SIMT GPU and SRAM. The [AXI wrapper](fpga/pynq/uma_axi.sv) lets the ARM supply samples and weights, start a batch and read the captured hardware results. The [RISC-V firmware](research/stream/measure.py) schedules the jobs. The [GPU program](research/firmware.py) loads the operands, multiplies and accumulates four taps per real output, then writes the result. The UMA path shares SRAM. The split path uses [the copy engine](rtl/copy_dma.sv) under serial or overlapping scheduling.

Each 512-sample complex frame uses **512 hardware batches, 2,048 GPU launches and 1,048,576 real products**. In the notebook, the ARM packs tiles, combines the four real products for complex arithmetic, sums across tap groups in 64-bit integers and rescales the result. NumPy convolution checks the output independently. This is a hardware-assisted receiver with host accumulation.

[Hardware evidence for 21 frames](fpga/pynq/study/figures/hardware_evidence.csv) · [Performance data](fpga/pynq/study/figures/frame_metrics.csv)

#### PYNQ notebook performance

| Schedule | Marker ms | Full FPGA ms | End-to-end ms | End-to-end FPS | Complex kSa/s | GPU busy | DMA overlap |
|---|---:|---:|---:|---:|---:|---:|---:|
| UMA | 14.536 | 63.258 | 300.293 | 3.330 | 1.705 | 98.06% | N/A |
| Serial DMA | 26.332 | 75.055 | 311.428 | 3.211 | 1.644 | 54.13% | 0.00% |
| Overlap DMA | 18.448 | 67.170 | 304.045 | 3.289 | 1.684 | 80.04% | 77.79% |

One frame contains 512 valid complex samples. End-to-end FPS is 1,000 divided by the median frame time in ms over six timed frames, including ARM packing, AXI I/O, polling, counter reads, and reconstruction. FPGA programming, channel generation and reference validation are outside that timer. Marker time sums the 512 firmware intervals. Full FPGA time also counts RISC-V setup and result collection. Neither on-chip interval includes gaps between batches.

![Optical frame rates under two timing boundaries](fpga/pynq/study/figures/10-fps.png)

![Latency breakdown and speedup over serial DMA](fpga/pynq/study/figures/11-breakdown.png)

#### Four-tap baseline

| Schedule | Cycles | Marker µs | Mword/s | Marker FPS | Useful words/cycle |
|---|---:|---:|---:|---:|---:|
| UMA | 2,839 | 28.390 | 18.034 | 35,223.3 | 0.1803 |
| Serial DMA | 5,143 | 51.431 | 9.955 | 19,443.7 | 0.0996 |
| Overlap DMA | 3,603 | 36.030 | 14.210 | 27,754.4 | 0.1421 |

The baseline counts one four-job ramp batch as 512 real words. Its marker FPS excludes input preparation and readback. The workload differs from both the reuse experiment and the optical frame. Efficiency is work per cycle. No power measurements were taken.

#### Optical accuracy

All three schedules matched all 262,144 real partial sums in an audit frame and every complex output in each timed frame. RMS error vector magnitude fell from 139.281% to 1.797% with the fixed-point implementation. The floating-point reference reached 0.357%. The receiver made zero bit errors in this 512-bit noiseless test. This sample does not establish a field bit-error rate.

![Dispersed, floating-point and KD240 constellations](fpga/pynq/study/figures/05-constellations.png)

For the optical filtering background see S. J. Savory, [Digital filters for coherent optical receivers](https://doi.org/10.1364/OE.16.000804), *Optics Express* 16, 804–817 (2008).

## Overlapping DMA and the reuse crossover

[Verified results and IEEE ESL paragraph](results/stream/k24_100/results.md) · [Measurements](results/stream/k24_100/summary.csv)

At 100 MHz, maximum-delay post-route simulation verified all 1,536 FIR outputs with zero reported timing violations. Global UMA took 28.39 µs, serial DMA 51.43 µs and overlapping DMA 36.03 µs. These intervals exclude initialization and final validation.

[Optimized K24 FIR implementation](results/stream/k24_100/README.md) · [Previous 25 MHz study](results/stream/k24/results.md)

All three optimized FIR routes meet the 100 MHz internal clock. The integrated GPU implements the six ALU operations selected by the instruction decoder and uses one DSP per lane. The standalone full ALU retains division.

[Stream study and FPGA demo](research/stream/README.md) · [Timing figure](results/stream/crossover.png) · [Independent batch predictions](results/stream/transfer.csv)

Four FIR-128 jobs take 5,143 cycles with serial DMA, 3,603 with double buffering and 2,839 with Global UMA. With 96 additional CPU scratch reads per launch, the first split-memory win occurs at 27 launches per resident job. These are matched RTL batches using optional launch offsets. The older single-buffer results and routed timings below use the original launch interface.

## Matched RTL benchmarks

Sharing SRAM saved **1,602 execution cycles** on a 16 × 16 matrix multiplication. The CPU and GPU used the same buffers, so the system avoided copying inputs to the GPU and copying results back. Reusing those buffers for 32 launches saved the same 1,602 cycles across the batch. The speedup fell from **1.375× to 1.012×** as computation took up more of the run.

![Global UMA speedup over serialized Split+DMA for five workloads, measured over execution and over the full run](results/benchmarks/uma-vs-dma.png)

Each cell below gives **execution / end-to-end cycles**. Execution includes launch, status polling and any required transfers. The full run also includes CPU initialization and verified readback. Speedup divides serialized Split+DMA cycles by Global UMA cycles for the same interval.

| Workload | Global UMA | Split+DMA | Speedup |
|---|---:|---:|---:|
| 16 × 16 matrix, 1 launch | 4,267 / 16,578 | 5,869 / 18,180 | 1.375× / 1.097× |
| 16 × 16 matrix, 32 launches | 136,611 / 148,922 | 138,213 / 150,524 | 1.012× / 1.011× |
| Four-tap FIR, 512 outputs | 2,783 / 20,818 | 4,911 / 22,946 | 1.765× / 1.102× |
| 3 × 3 cross-correlation, 512 outputs | 5,842 / 25,203 | 8,173 / 27,534 | 1.399× / 1.092× |
| Stride-2, 512 updates | 1,054 / 30,258 | 6,233 / 35,437 | 5.914× / 1.171× |

Global grants one requester at a time. Precise can grant CPU and GPU requests together when they touch different banks. Both took the same time on the status-only cases above. With four mixed operations per poll, the 512-output FIR took 2,956 cycles on Precise and 2,854 on Global.

[22 paired comparisons](results/benchmarks/comparison.csv) · [66 measured runs](results/benchmarks/cycles.csv) · [1,083 checked cases](results/benchmarks/full.csv). These datasets overlap.

## Kria K24 timing and readback

All four routed 100 MHz builds passed maximum-delay SDF simulation in Vivado 2025.2. Each verified **16 of 16 addition results with zero timing violations**. The cycle counts below span the firmware markers for this addition test. Follow a mode name to inspect its verdict.

| 100 MHz route | LUTs | BRAM tiles | Setup slack (ns) | Hold slack (ns) | Cycles |
|---|---:|---:|---:|---:|---:|
| [Global UMA](results/verification/uma_100mhz.txt) | 10,295 | 8 | +3.355 | +0.013 | 60 |
| [Precise UMA](results/verification/precise_100mhz.txt) | 10,383 | 8 | +3.691 | +0.011 | 60 |
| [Split+DMA, automatic](results/verification/dma_100mhz.txt) | 12,391 | 2 | +2.860 | +0.014 | 219 |
| [Split+DMA, forced BRAM](results/verification/split_sram_bram_100mhz.txt) | 10,798 | 10 | +3.626 | +0.012 | 219 |

Precise used **88 more LUTs** than Global. The forced-BRAM DMA route used 1,593 fewer LUTs and eight more BRAM tiles than automatic mapping. Placement also differed. Earlier automatic placements produced unknown data despite clean timing checks, so the passing result applies to the tested placement and workload.

Precise also passed [readback at 6.330 ns](results/verification/precise_6330ps.txt) (**157.978 MHz**, +0.021 ns setup slack). The two faster [sweep points](results/verification/sweep.csv) failed static timing. These are internal-clock and post-route simulation results. Board I/O and on-device operation remain unverified.

[Matched route measurements](results/verification/k24.csv) cover the revised experimental builds, including reset inference and placement changes. This results update leaves the published RTL and build scripts at their earlier revision. The older studies below use different builds or polling policies.

## Architecture and earlier studies

[Learn the architecture through 21 diagrams, a worked addition and self-check questions.](report/architecture/README.md)

[Read the architecture results report, including benchmark graphs, FPGA costs and comparisons with FGPU and Vortex.](research/architecture-results.md)

[Publication figures and reproduced numerical results](research/publication/README.md)

[Python RTL tests, module activity timelines and system performance graphs](research/activity/README.md)

[Bank-aware SRAM and DMA study with matched polling, FPGA utilization, power estimates and reproducible measurements](research/bank_study/README.md)

## Controlled architecture benchmarks (historical polling)

The same scalar pipeline now runs each workload in three configurations: unified 16 KiB SRAM, split 8 + 8 KiB SRAM with CPU copies, and CPU-only scalar execution with 16 KiB SRAM. Firmware initializes the input data on the CPU in all cases. The timing interval includes accelerator launch, polling and both copies where applicable, and ends when the result is resident in host memory. CPU readback checks every result against a software oracle.

| Workload | Scalar cycles | Split + CPU copy cycles | UMA cycles | Scalar / UMA |
|---|---:|---:|---:|---:|
| 16 × 16 tiled matrix multiplication | 85,863 | 13,498 | 5,301 | 16.20× |
| 512-output four-tap FIR | 43,528 | 15,165 | 2,927 | 14.87× |
| 512-output 3 × 3 cross-correlation | 98,952 | 19,449 | 6,152 | 16.08× |
| 512 strided updates | 8,712 | 31,782 | 1,157 | 7.53× |

For addition, scalar execution wins at one through three logical elements; UMA wins at four. UMA also beats the CPU-copy accelerator at the smallest tested size of one. [Experiment setup, raw counters, physical results and reproduction instructions](research/README.md)

In the earlier study, the Zynq-7000 implementation closes at 105 MHz. On Kria K24 the routed UMA addition build passes at 157 MHz and fails at 158 MHz on the same placement and routing. At equal 16 KiB capacity, UMA uses 1,008 fewer LUTs and 515 fewer registers than split SRAM with CPU copying, and consumes six more BRAM tiles. [Routed area, timing and DRC reports](research/README.md#routed-area-and-clock-limits)

For the 16-element addition at 50 MHz, an 820 ns trace from the routed functional netlist gives a Vivado estimate of 26 mW dynamic and 131 mW total on-chip, or approximately 1,330 and 6,710 pJ per addition, respectively. The SAIF matched 60% of routed nets. [Power methodology and report](research/README.md#power-from-the-routed-netlist)

## Follow a transaction

```mermaid
flowchart LR
    CPU["RV32I CPU"] -->|scalar requests| MAP["Address decode"]
    MAP -->|data access| RAM["Arbiter and 16 SRAM banks"]
    MAP -->|START| CTRL["Launch and status"]
    CTRL -->|run| GPU["4 warps × 16 lanes"]
    GPU -->|masked line requests| RAM
    RAM -->|line response| GPU
    GPU -->|finished| CTRL
    CTRL -->|status read| CPU
    RAM -->|scalar response| CPU
```

The CPU fetches, decodes, executes, accesses memory and writes back. The memory handshake can hold the pipeline while forwarding keeps pending results available. The GPU scheduler selects a warp and instruction. Its register file supplies lane operands, its SIMT ALU computes lane results or addresses, and its memory scheduler groups active lanes by line. Both processors fetch from private instruction ROMs. Sharing applies to physical data storage. Software establishes buffer ownership by initializing before START and reading results after DONE.

| Explore | Entry point |
|---|---|
| Launch logic, status and bus routing | [SoC top](rtl/uma_soc.sv) |
| Pipeline stages, hazards and forwarding | [CPU top](rtl/cpu/pipeline_top.v) |
| Warp scheduling, arithmetic and load writeback | [GPU top](rtl/gpu/gpu_top.sv) |
| Bank selection, arbitration and masked writes | [Shared SRAM](rtl/shared_sram.sv) |
| Module interfaces, widths and child instances | [RTL module reference](#rtl-module-reference) |

## Run the design

From this directory, run `make test` with GNU Make and Icarus Verilog. Run `make add`, `make dot`, or `make mul` for a single workload. Run `make lint` with Verilator for the integrated RTL.

To change the CPU initialization values, edit the input vectors in `programs/build_demo.py`, run `make firmware` with Python 3, then run `make test`. The generated hex files contain instructions. Shared SRAM starts with unspecified contents and retains its contents across reset. Each CPU demo initializes every input and output word it uses with store instructions.

## Memory and launch

| CPU byte address | Function |
|---|---|
| 0x0000–0x3FFF | Shared data, aligned 32-bit CPU loads and stores |
| 0x4000 | Write 1 to start the preloaded GPU program while idle. A start while busy is ignored. Reads return zero. |
| 0x4004 | Status bit 0 is busy. Bit 1 is done and stays set until the next accepted launch or reset. Writes are ignored. |

GPU word index *w* corresponds to CPU byte address *4w*. GPU loads take the low 16 bits, and GPU stores zero-extend their 16-bit value to a full word. An invalid data address raises the sticky SoC fault output until reset. An invalid read returns zero and an invalid store has no effect.

Sixteen 256-word banks serve either one scalar CPU access or one aligned 16-word GPU line. The arbiter uses round-robin selection when both requesters are ready to issue. A request transfers on valid and ready. The requester receives a response after the clock edge that reads or writes the banks. The coalescer waits for each response and combines results across lines. A warp resumes when its final response has arrived and load writeback has occurred. Completion means all warps have halted.

The CPU MEM stage holds younger instructions during a pending access. A single accepted store commits once. A load response is registered before forwarding to the next instruction in EX. A taken branch discards younger instructions. Polling GPU status orders the demo's output reads after GPU completion.

## Programs and outputs

Each target pairs a CPU instruction ROM with a GPU instruction ROM. The CPU writes 16 words of A starting at byte address `0x0000`, 16 words of B at `0x0040`, and 16 sentinel values (`0xFFFFFFFE`) into C at `0x0080`. It writes START, polls STATUS until DONE, then reads and compares all 16 outputs. It repeats with fresh inputs before writing its final signature to `0x0100`. A signature of 1 means both launches passed. A mismatch branches to firmware that writes 0. [CPU firmware generator](programs/build_demo.py) · [System testbench](tests/soc_tb.sv)

| Command | CPU / GPU instruction images | What the GPU computes | Worked output from launch 1 |
|---|---|---|---|
| `make add` | [CPU](programs/cpu_add.hex) / [GPU](programs/gpu_add.hex) | Adds corresponding 16-bit elements. Addition firmware sets A[0] to −1 to exercise wraparound. | C[0] = (0xFFFF + 1) mod 65536 = 0. C[3] = 13 + 4 = **17**. |
| `make dot` | [CPU](programs/cpu_dot.hex) / [GPU](programs/gpu_dot.hex) | Multiplies corresponding elements and stores all 16 products. There is no sum reduction. | C[3] = 13 × 4 = **52**. |
| `make mul` | [CPU](programs/cpu_mul.hex) / [GPU](programs/gpu_mul.hex) | Multiplies two row-major 4 × 4 matrices. Each output sums four products from a row of A and a column of B. | C[0,3] = 10×4 + 11×3 + 12×2 + 13×1 = **110**. |

For launch number `r` (1 or 2), the shipped firmware uses `A[i] = 10*r + i` and `B[i] = r + (i % 5)`, with the A[0] override for addition. For all three programs, the fourth output word is at CPU byte address `0x008C`. Reading that same address in the first launch gives **17**, **52**, or **110** depending on the GPU image.

### All CPU readbacks from both launches (decimal, in address order)

A new line begins every four consecutive words. For matrix multiplication each line is a matrix row.

**add**

```text
Launch 1                 Launch 2
  0  13  15  17            1  24  26  28
 19  16  18  20           30  27  29  31
 22  24  21  23           33  35  32  34
 25  27  29  26           36  38  40  37
```

**dot**

```text
Launch 1                 Launch 2
 10  22  36  52           40  63  88 115
 70  15  32  51          144  50  78 108
 72  95  20  42          140 174  60  93
 66  92 120  25          128 165 204  70
```

**mul**

```text
Launch 1                 Launch 2
152 143 129 110          368 349 325 296
204 191 173 150          436 413 385 352
256 239 217 190          504 477 445 408
308 287 261 230          572 541 505 464
```


The simulator prints a summary after the CPU writes its pass signature. For example, `make add` prints:

```text
PASS programs/gpu_add.hex: two launches, 96 CPU initialization stores, 32 verified results
```

The counts come from 48 initialization stores (16 each for A, B and C) and 16 verified loads per launch. The other targets print the same counts with their respective GPU image names.

## Read the original simulated waveforms

These archived figures and VCDs show the first launch of each shipped program before the store-packing pipeline change. Current RTL adds one preparation cycle per GPU store line; a fresh capture can have different timestamps. At a rising clock edge, `gpu_fire` marks an accepted line request. If `line_write` is high at that edge, SRAM accepts a store. The dashed markers identify those edges. `line_rsp` acknowledges the transaction. The figures use nanoseconds; the raw VCD files use a 1 ps timescale.

### Addition

![Addition waveform showing lane 3 store data of 17 at the accepted write edge at 1905 ns](report/waveforms/add-store.png)

At **1,905 ns**, the GPU stores the full C line with mask `0xFFFF`. The fourth word carries 17. In the full trace, the CPU requests that word at **2,265 ns** and receives 17 with `cpu_rsp` at **2,275 ns**. The response edge is where the CPU can use the value. [Full addition VCD](report/waveforms/add.vcd)

### Element-wise multiplication

![Element-wise multiplication waveform showing lane 3 store data of 52 at 1905 ns](report/waveforms/dot-store.png)

The first output store uses the same edge and mask as addition, but `lane3_store` carries **52**. Timing alone cannot distinguish the two computations here. The data bus and CPU readback reveal which operation ran. [Full element-wise multiplication VCD](report/waveforms/dot.vcd)

### Matrix multiplication

![Matrix multiplication waveform showing two accepted stores with different word masks](report/waveforms/mul-store.png)

At **3,005 ns** and **3,085 ns**, both stores target GPU line base word 32, the beginning of C. Their masks are hexadecimal **0001** and **0010**. The first enables word 0 of the line (C[0,0] = 152), and the second enables word 4 (C[1,0] = 204). The remaining words retain their previous contents at each write. [Full matrix multiplication VCD](report/waveforms/mul.vcd)

To reproduce a capture from the repository root, set `k` to `add`, `dot`, or `mul`. The command writes the selected VCD and records the values sampled at each rising edge in a text log.

```sh
k=add
mkdir -p build
iverilog -g2012 -s capture_add -o "build/capture_$k" \
  "-Pcapture_add.CPU_IMAGE=\"programs/cpu_${k}.hex\"" \
  "-Pcapture_add.GPU_IMAGE=\"programs/gpu_${k}.hex\"" \
  "-Pcapture_add.VCD_FILE=\"report/waveforms/${k}.vcd\"" \
  report/waveforms/capture_add.sv rtl/cpu/*.v rtl/gpu/*.v rtl/gpu/*.sv rtl/*.sv tests/soc_tb.sv
vvp "build/capture_$k" > "build/capture_$k.log"
gtkwave "report/waveforms/${k}.vcd"
```

### Import into an existing Vivado project

1. In **Add Sources → Add or Create Design Sources**, add the files under `rtl/`, including the `cpu` and `gpu` subdirectories. Set `uma_soc` as the design top. Testbenches belong under **Simulation Sources**.
2. Vivado infers SystemVerilog from `.sv`. If your project already contains the earlier `.v` copies of `warp_scheduler`, `gpu_top`, `memory_scheduler`, `reg_file_simt` and `simt_alu`, select those five files in **Sources → Source File Properties** and set **File Type** to **SystemVerilog**. Alternatively, remove the old project entries and add their updated `.sv` counterparts once.
3. Run **Open Elaborated Design**. For a firmware-backed build, the ROM parameters refer to `programs/cpu_add.hex` and `programs/gpu_add.hex`. The supplied FPGA build script reads these from the repository root. If your GUI run uses a separate run directory, point the two image parameters at the corresponding accessible files.

## Original FPGA synthesis and routed timing

Run `make fpga` with Vivado on PATH. For a custom installation use `make fpga VIVADO=<path-to-vivado>/bin/vivado`. Set `PART` and `CLOCK_MHZ` to override the reference device and clock. The flow builds the default addition firmware, writes synthesis and routed checkpoints under `build/fpga`, and checks internal setup and hold slack.

Vivado 2025.2 fully routed 16,926 nets on the XC7Z020-CLG400-1 at 50 MHz. Worst setup slack was +0.838 ns and worst hold slack was +0.020 ns. The design used 11,405 LUTs, 6,749 registers, and 16 RAMB18E1 primitives. The longest setup path was inside the GPU memory scheduler, from the queue pointer to the write-enable logic for store line data.

These results cover the internal clock domain with the default ROM images. The five external ports still require board pin locations and I/O standards, plus board-specific interface timing for reset and status. This earlier build flagged asynchronously reset CPU registers driving block RAM controls (REQP-1840), which leaves memory behavior during asynchronous reset assertion outside the timing result, and the standalone programmable-logic design triggers the Zynq PS7 integration warning. See `build/fpga/drc.rpt` before using the design on hardware.

### K24 device targeted by the KD240 kit

The default addition design also routed on `xck24-ubva530-2LV-c` in Vivado 2025.2. At 50 MHz all 16,300 routable nets completed, with +9.000 ns worst internal setup slack and +0.011 ns worst hold slack. The implementation used 11,844 CLB LUTs, 6,774 registers, 16 RAMB18E2 blocks and zero DSPs. Reproduce it with `make fpga PART=xck24-ubva530-2LV-c CLOCK_MHZ=50`. This writes to the same build directory as the reference target.

Execution on a physical KD240 is unverified. The standalone top has five ports with outstanding pin-location and I/O-standard checks. Board bring-up requires a clock and reset connection, a constrained wrapper, and observation of the CPU pass signature after programming.

### LUT utilization

![LUT utilization before and after routing on the XC7Z020 and K24, as a percentage of each device’s LUT capacity](report/figures/lut-utilization.png)

Vivado 2025.2 built the same default addition workload with a 50 MHz clock constraint on each target. The K24 uses more LUTs after routing than the XC7Z020 (11,844 versus 11,405), but a smaller share of the device (16.79% versus 21.44%). Each bar uses the capacity of its own device as the denominator.

### Synthesized circuit on K24

The first diagram shows the hierarchy Vivado retained in the synthesized `uma_soc` netlist. Counts include descendants. Vivado attributes logic to its rebuilt hierarchy, so a gate implementing a top-level control function can appear under a child instance.

```mermaid
flowchart TB
    S["uma_soc · 12,020 LUTs · 6,774 flip-flops"] --- C["cpu · 913 LUTs · 361 flip-flops"]
    S --- G["gpu · 9,889 LUTs · 6,400 flip-flops"]
    S --- M["memory · 1,218 LUTs · 8 flip-flops · 16 RAMB18E2"]
    S --- T["Top-level logic · 0 LUTs · 5 flip-flops"]
```

The gate-level detail below follows the SoC completion signal. Each arrow is a pin connection from the synthesized checkpoint. The six inputs of `done_i_1` feed one LUT6. Its output drives the D pin of the `done_reg` flip-flop. The Q feedback on the left comes from that same register, allowing DONE to remain asserted across clock cycles. The figure shows the data inputs to the register. Clock and constant control pins are omitted for readability.

![Synthesized DONE circuit with the six drivers of the LUT6, its D connection to done_reg, and the registered output](report/figures/k24-synthesized.png)

### Implemented circuit on K24

![K24 tile map showing CPU, GPU, SRAM and top-level cell placement, with a detail view of the worst internal setup path’s routed nets](report/figures/k24-implemented.png)

The left panel locates placed primitives from `post_route.dcp` on Vivado’s device tile grid. A tile can contain cells from multiple hierarchies, so marker area is unsuitable for estimating LUT usage. The right panel zooms in on the routed nets of the worst internal setup path in the GPU memory scheduler. It starts at `queue_pointer_reg[1]` and ends at the clock enable of `sw_line_out_reg[3][15]`. Green marks tiles containing programmable routing switches used by those nets, including branches to other loads.

Of the **10.598 ns** data-path delay, **2.555 ns** came from logic and **8.043 ns** from routing. The path met the 20 ns constraint with **+9.000 ns setup slack** after Vivado accounted for clock timing. These are post-route timing estimates for the K24 device.

To inspect either circuit at full detail, run `make fpga PART=xck24-ubva530-2LV-c CLOCK_MHZ=50`. Open `build/fpga/post_synth.dcp` in Vivado and select cells in **Netlist → Schematic**, or open `build/fpga/post_route.dcp` and select **Device** to inspect physical placement and routing.

## Whole-system UVM regression

Run `make verify XSIM_BIN=<path-to-vivado>/bin` after replacing the placeholder. This runs Verilator lint, the six Icarus tests and the XSim UVM 1.2 regression. With Vivado tools on PATH, use `make verify`. For UVM alone use `make uvm`. Set `UVM_SEED` to reproduce a different pair of input matrices per kernel (default 1729). Logs are written under `build/uvm/`.

The UVM test drives reset. CPU firmware supplies the memory and launch traffic. A passive monitor observes accepted CPU word and GPU line transactions, responses, and status. The scoreboard reconstructs SRAM contents from writes, computes expected results from the CPU's observed input buffers, and compares the GPU's masked stores and the CPU's subsequent loads. It also checks response ownership, launch and completion order, busy polling, and a fresh set of 48 initialization stores before each launch.

Each kernel runs once with its shipped firmware and once with seeded inputs. Each case interrupts the first launch during a GPU read, reboots the CPU, and checks two completed launches. Matrix multiplication must also exercise simultaneous CPU and GPU requests. A separate negative control pairs the addition CPU program with the element-wise multiplication GPU image. The regression requires the scoreboard to identify the incorrect GPU store before the firmware reports its result.

The verification scope is the three supplied workloads and the documented directed corner cases. The reset scenario exercises RTL simulation. Electrical reset behavior, board I/O, and physical FPGA execution remain board-level validation items.

## Results and research directions

Six positive UVM cases checked 192 output words across twelve completed launches. The negative control detected a mismatched kernel. These results establish correctness for the exercised workloads. Memory contention, access pattern and warp scheduling can all affect latency.

- **Arithmetic coverage.** Add directed signed comparison and high-product tests and address the corner cases before extending ISA correctness claims.
- **Lane mapping.** Compare the shipped matrix multiply with a mapping that assigns distinct output cells to lanes. Hold inputs, clock and SRAM capacity constant.
- **Cost of sharing.** Extend the measured CPU-copy baseline with a burst DMA engine and overlapped transfers.
- **Hardware evidence.** Capture accepted START, GPU writes, DONE and the CPU signature on the KD240. Archive firmware, tool version, clock constraints and waveform alongside measurements.

## RTL module reference

[System modules](#system-modules) · [CPU modules](#cpu-modules) · [GPU modules](#gpu-modules)

Read each diagram from left to right. Yellow groups are input pins, red groups are output pins, and blue blocks show the operation inside the module. The small green labels give the width **of each named pin** in its group. For an array, 16 × 32 bits means sixteen 32-bit elements. Widths follow the default integrated SoC configuration. Child links lead to the next level of the hierarchy.

### System modules

[uma_soc](#uma_soc) · [shared_sram](#shared_sram) · [scalar_sram](#scalar_sram) · [split_sram](#split_sram)

#### uma_soc

An accepted CPU store of 1 to byte address 0x4000 starts the GPU when idle. The top routes ordinary data accesses to shared SRAM, returns status reads locally and holds the GPU in reset between jobs. When the running GPU reports all warps finished, the top clears busy and latches done. [RTL](rtl/uma_soc.sv#L1)

```mermaid
flowchart LR
    M["uma_soc · MMIO and SRAM routing"]:::logic
    P1["clk, reset"]:::inputPin --- W1("1 bit"):::width --> M
    M --- W2("1 bit"):::width --> P2["busy, done, fault"]:::outputPin
    classDef inputPin fill:#fff1ab,stroke:#9e7b00,color:#302600
    classDef outputPin fill:#ffdbdf,stroke:#ae3743,color:#5a1520
    classDef logic fill:#deecff,stroke:#356fa5,color:#123454
    classDef width fill:#f0faf2,stroke:#72a37a,color:#176029,font-size:11px
```

**Child modules** · [pipeline_top](#pipeline_top) · [gpu_top](#gpu_top) · [shared_sram](#shared_sram) · [scalar_sram](#scalar_sram) · [split_sram](#split_sram)

#### shared_sram

Sixteen banks hold 256 words each. A CPU address selects one bank and row. A GPU request selects an aligned line and uses one mask bit per word on a store. When both ports request service, the arbiter selects a requester and sends the response to the owner of that transfer. Invalid accesses set a sticky fault. [RTL](rtl/shared_sram.sv#L2)

```mermaid
flowchart LR
    M["shared_sram · Grant → bank select → response"]:::logic
    P1["clk, reset, cpu_valid"]:::inputPin --- W1("1 bit"):::width --> M
    P2["cpu_write, gpu_valid, gpu_write"]:::inputPin --- W2("1 bit"):::width --> M
    P3["cpu_addr, cpu_wdata"]:::inputPin --- W3("32 bits"):::width --> M
    P4["gpu_addr, gpu_mask"]:::inputPin --- W4("16 bits"):::width --> M
    P5["gpu_wdata"]:::inputPin --- W5("16 × 32 bits"):::width --> M
    M --- W6("1 bit"):::width --> P6["cpu_ready, cpu_rsp, gpu_ready"]:::outputPin
    M --- W7("1 bit"):::width --> P7["gpu_rsp, fault"]:::outputPin
    M --- W8("32 bits"):::width --> P8["cpu_rdata"]:::outputPin
    M --- W9("16 × 32 bits"):::width --> P9["gpu_rdata"]:::outputPin
    classDef inputPin fill:#fff1ab,stroke:#9e7b00,color:#302600
    classDef outputPin fill:#ffdbdf,stroke:#ae3743,color:#5a1520
    classDef logic fill:#deecff,stroke:#356fa5,color:#123454
    classDef width fill:#f0faf2,stroke:#72a37a,color:#176029,font-size:11px
```

#### scalar_sram

The scalar baseline accesses one word per grant. An accepted write updates that word. An accepted read registers the value, and the port acknowledges either operation on the following cycle. An out-of-range or misaligned address sets the sticky fault. The split architecture uses the same module for the private host half. [RTL](rtl/scalar_sram.sv)

```mermaid
flowchart LR
    I["clk, reset, valid, write; addr and wdata (32 bits)"] --> M["Word-indexed synchronous SRAM"] --> O["ready, rsp, fault; rdata (32 bits)"]
```

#### split_sram

The host address decoder selects the 8 KiB scalar memory below 0x2000 or the CPU copy port of the 8 KiB GPU memory at 0x2000–0x3FFF. The GPU addresses only its local memory. Each response selects its originating port. Simultaneous host-side traffic can proceed independently of a GPU line access. [RTL](rtl/split_sram.sv)

```mermaid
flowchart LR
    CPU["CPU word port"] --> Decode["Address decode"]
    Decode --> Host["scalar_sram: 8 KiB"]
    Decode --> Device["shared_sram: 8 KiB"]
    GPU["GPU masked line port"] --> Device
    Host --> Response["CPU response"]
    Device --> Response
    Device --> Line["GPU line response"]
```

### CPU modules

[pipeline_top](#pipeline_top) · [fetch_cycle](#fetch_cycle) · [PC](#pc) · [pc_adder](#pc_adder) · [cpu_instruction_memory](#cpu_instruction_memory) · [decode_cycle](#decode_cycle) · [control_unit](#control_unit) · [cpu_main_decoder](#cpu_main_decoder) · [alu_decoder](#alu_decoder) · [registerFile](#registerfile) · [sign_extend](#sign_extend) · [execute_cycle](#execute_cycle) · [mux](#mux) · [mux_3_by_1](#mux_3_by_1) · [cpu_alu](#cpu_alu) · [hazard_unit](#hazard_unit) · [memory_cycle](#memory_cycle) · [writeback_cycle](#writeback_cycle)

#### pipeline_top

Connects the five CPU stages and bypass network. A load or store in MEM holds pipeline advancement until a response arrives. The issued flag suppresses duplicate bus requests during the wait, and wb_retired prevents repeated register writes. A returned load is captured for one cycle before it feeds the memory bypass into EX. [RTL](rtl/cpu/pipeline_top.v#L1)

```mermaid
flowchart LR
    M["pipeline_top · Stage advance and request tracking"]:::logic
    P1["clk, rst, req_ready"]:::inputPin --- W1("1 bit"):::width --> M
    P2["rsp_valid"]:::inputPin --- W2("1 bit"):::width --> M
    P3["rsp_data"]:::inputPin --- W3("32 bits"):::width --> M
    M --- W4("1 bit"):::width --> P4["req_valid, req_write"]:::outputPin
    M --- W5("32 bits"):::width --> P5["req_addr, req_wdata"]:::outputPin
    classDef inputPin fill:#fff1ab,stroke:#9e7b00,color:#302600
    classDef outputPin fill:#ffdbdf,stroke:#ae3743,color:#5a1520
    classDef logic fill:#deecff,stroke:#356fa5,color:#123454
    classDef width fill:#f0faf2,stroke:#72a37a,color:#176029,font-size:11px
```

**Child modules** · [fetch_cycle](#fetch_cycle) · [decode_cycle](#decode_cycle) · [execute_cycle](#execute_cycle) · [memory_cycle](#memory_cycle) · [writeback_cycle](#writeback_cycle) · [hazard_unit](#hazard_unit)

#### fetch_cycle

Chooses the sequential PC or the target calculated in EX, fetches the instruction and latches its PC and PC+4 for decode. When an enabled redirect occurs, it clears the buffered instruction so a wrong-path instruction cannot advance. [RTL](rtl/cpu/fetch_cycle.v#L1)

```mermaid
flowchart LR
    M["fetch_cycle · Next PC → ROM → IF/ID"]:::logic
    P1["enable, clk, rst"]:::inputPin --- W1("1 bit"):::width --> M
    P2["PCSrcE"]:::inputPin --- W2("1 bit"):::width --> M
    P3["PCTargetE"]:::inputPin --- W3("32 bits"):::width --> M
    M --- W4("32 bits"):::width --> P4["InstrD, PCD, PCPlus4D"]:::outputPin
    classDef inputPin fill:#fff1ab,stroke:#9e7b00,color:#302600
    classDef outputPin fill:#ffdbdf,stroke:#ae3743,color:#5a1520
    classDef logic fill:#deecff,stroke:#356fa5,color:#123454
    classDef width fill:#f0faf2,stroke:#72a37a,color:#176029,font-size:11px
```

**Child modules** · [mux](#mux) · [PC](#pc) · [pc_adder](#pc_adder) · [cpu_instruction_memory](#cpu_instruction_memory)

#### PC

Samples PC_next on a rising edge when enabled. Active-low synchronous reset sets PC to zero. A disabled clock edge preserves the current fetch address during a stall. [RTL](rtl/cpu/PC.v#L4)

```mermaid
flowchart LR
    M["PC · Enabled PC register"]:::logic
    P1["enable, clk, rst"]:::inputPin --- W1("1 bit"):::width --> M
    P2["PC_next"]:::inputPin --- W2("32 bits"):::width --> M
    M --- W3("32 bits"):::width --> P3["PC"]:::outputPin
    classDef inputPin fill:#fff1ab,stroke:#9e7b00,color:#302600
    classDef outputPin fill:#ffdbdf,stroke:#ae3743,color:#5a1520
    classDef logic fill:#deecff,stroke:#356fa5,color:#123454
    classDef width fill:#f0faf2,stroke:#72a37a,color:#176029,font-size:11px
```

#### pc_adder

Computes a + b combinationally. Fetch ties b to four to find the next instruction byte address. Execute reuses the same module with an immediate to form a PC-relative target. [RTL](rtl/cpu/pc_adder.v#L4)

```mermaid
flowchart LR
    M["pc_adder · 32-bit addition"]:::logic
    P1["a, b"]:::inputPin --- W1("32 bits"):::width --> M
    M --- W2("32 bits"):::width --> P2["c"]:::outputPin
    classDef inputPin fill:#fff1ab,stroke:#9e7b00,color:#302600
    classDef outputPin fill:#ffdbdf,stroke:#ae3743,color:#5a1520
    classDef logic fill:#deecff,stroke:#356fa5,color:#123454
    classDef width fill:#f0faf2,stroke:#72a37a,color:#176029,font-size:11px
```

#### cpu_instruction_memory

Loads the CPU firmware into a 1,024-word ROM. Bits 11 through 2 of the byte address select an instruction. Reset or a nonzero upper address returns zero. [RTL](rtl/cpu/instruction_memory.v#L4)

```mermaid
flowchart LR
    M["cpu_instruction_memory · Word-indexed firmware ROM"]:::logic
    P1["rst"]:::inputPin --- W1("1 bit"):::width --> M
    P2["A"]:::inputPin --- W2("32 bits"):::width --> M
    M --- W3("32 bits"):::width --> P3["RD"]:::outputPin
    classDef inputPin fill:#fff1ab,stroke:#9e7b00,color:#302600
    classDef outputPin fill:#ffdbdf,stroke:#ae3743,color:#5a1520
    classDef logic fill:#deecff,stroke:#356fa5,color:#123454
    classDef width fill:#f0faf2,stroke:#72a37a,color:#176029,font-size:11px
```

#### decode_cycle

Decodes the instruction, reads both source operands and reconstructs the immediate. When enabled, it latches operand values, register IDs, PC values and execution controls for EX. It also identifies JALR so EX can use a register-relative target. [RTL](rtl/cpu/decode_cycle.v#L1)

```mermaid
flowchart LR
    M["decode_cycle · Instruction fields → ID/EX registers"]:::logic
    P1["enable, clk, rst"]:::inputPin --- W1("1 bit"):::width --> M
    P2["RegWriteW"]:::inputPin --- W2("1 bit"):::width --> M
    P3["InstrD, PCD, PCPlus4D"]:::inputPin --- W3("32 bits"):::width --> M
    P4["ResultW"]:::inputPin --- W4("32 bits"):::width --> M
    P5["RDW"]:::inputPin --- W5("5 bits"):::width --> M
    M --- W6("1 bit"):::width --> P6["jalrE, RegWriteE, ALUSrcE"]:::outputPin
    M --- W7("1 bit"):::width --> P7["MemWriteE, JumpE, BranchE"]:::outputPin
    M --- W8("2 bits"):::width --> P8["ResultSrcE"]:::outputPin
    M --- W9("3 bits"):::width --> P9["ALUControlE"]:::outputPin
    M --- W10("32 bits"):::width --> P10["RD1_E, RD2_E, Imm_Ext_E"]:::outputPin
    M --- W11("32 bits"):::width --> P11["PCE, PCPlus4E"]:::outputPin
    M --- W12("5 bits"):::width --> P12["RD_E, RS1_E, RS2_E"]:::outputPin
    classDef inputPin fill:#fff1ab,stroke:#9e7b00,color:#302600
    classDef outputPin fill:#ffdbdf,stroke:#ae3743,color:#5a1520
    classDef logic fill:#deecff,stroke:#356fa5,color:#123454
    classDef width fill:#f0faf2,stroke:#72a37a,color:#176029,font-size:11px
```

**Child modules** · [control_unit](#control_unit) · [registerFile](#registerfile) · [sign_extend](#sign_extend)

#### control_unit

Combines a main opcode decoder with a function-field decoder. The first produces broad controls and ALUOp. The second resolves ALUOp and instruction fields into the three-bit ALUControl passed to execute. [RTL](rtl/cpu/control_unit.v#L4)

```mermaid
flowchart LR
    M["control_unit · Opcode class → ALU operation"]:::logic
    P1["opcode, funct7"]:::inputPin --- W1("7 bits"):::width --> M
    P2["funct3"]:::inputPin --- W2("3 bits"):::width --> M
    M --- W3("1 bit"):::width --> P3["RegWrite, ALUSrc, MemWrite"]:::outputPin
    M --- W4("1 bit"):::width --> P4["Branch, Jump"]:::outputPin
    M --- W5("2 bits"):::width --> P5["ImmSrc, ResultSrc"]:::outputPin
    M --- W6("3 bits"):::width --> P6["ALUControl"]:::outputPin
    classDef inputPin fill:#fff1ab,stroke:#9e7b00,color:#302600
    classDef outputPin fill:#ffdbdf,stroke:#ae3743,color:#5a1520
    classDef logic fill:#deecff,stroke:#356fa5,color:#123454
    classDef width fill:#f0faf2,stroke:#72a37a,color:#176029,font-size:11px
```

**Child modules** · [cpu_main_decoder](#cpu_main_decoder) · [alu_decoder](#alu_decoder)

#### cpu_main_decoder

Maps the supported opcode classes to register-write, memory-write, jump and branch controls. ResultSrc chooses ALU, load or link data, while ImmSrc selects the immediate encoding. Load and store select addition for effective-address calculation. [RTL](rtl/cpu/main_decoder.v#L4)

```mermaid
flowchart LR
    M["cpu_main_decoder · Opcode-to-control logic"]:::logic
    P1["opcode"]:::inputPin --- W1("7 bits"):::width --> M
    M --- W2("1 bit"):::width --> P2["RegWrite, MemWrite, ALUSrc"]:::outputPin
    M --- W3("1 bit"):::width --> P3["Branch, Jump"]:::outputPin
    M --- W4("2 bits"):::width --> P4["ImmSrc, ResultSrc, ALUOp"]:::outputPin
    classDef inputPin fill:#fff1ab,stroke:#9e7b00,color:#302600
    classDef outputPin fill:#ffdbdf,stroke:#ae3743,color:#5a1520
    classDef logic fill:#deecff,stroke:#356fa5,color:#123454
    classDef width fill:#f0faf2,stroke:#72a37a,color:#176029,font-size:11px
```

#### alu_decoder

Selects addition for address calculations and subtraction for the branch equality test. For register arithmetic it uses funct3, opcode bit 5 and funct7 bit 5 to select add, subtract, set-less-than, OR or AND. [RTL](rtl/cpu/alu_decoder.v#L4)

```mermaid
flowchart LR
    M["alu_decoder · ALUOp and function decode"]:::logic
    P1["ALUOp"]:::inputPin --- W1("2 bits"):::width --> M
    P2["funct7, opcode"]:::inputPin --- W2("7 bits"):::width --> M
    P3["funct3"]:::inputPin --- W3("3 bits"):::width --> M
    M --- W4("3 bits"):::width --> P4["ALUControl"]:::outputPin
    classDef inputPin fill:#fff1ab,stroke:#9e7b00,color:#302600
    classDef outputPin fill:#ffdbdf,stroke:#ae3743,color:#5a1520
    classDef logic fill:#deecff,stroke:#356fa5,color:#123454
    classDef width fill:#f0faf2,stroke:#72a37a,color:#176029,font-size:11px
```

#### registerFile

Supplies two combinational reads and one rising-edge write. Writes to x0 are suppressed. If a read and enabled write target the same nonzero register, the read port forwards writeData. Reset gates the read outputs to zero. [RTL](rtl/cpu/registerFile.v#L4)

```mermaid
flowchart LR
    M["registerFile · 32 × 32-bit register bank"]:::logic
    P1["clk, rst, writeEnable"]:::inputPin --- W1("1 bit"):::width --> M
    P2["rs1, rs2, rd"]:::inputPin --- W2("5 bits"):::width --> M
    P3["writeData"]:::inputPin --- W3("32 bits"):::width --> M
    M --- W4("32 bits"):::width --> P4["readData1, readData2"]:::outputPin
    classDef inputPin fill:#fff1ab,stroke:#9e7b00,color:#302600
    classDef outputPin fill:#ffdbdf,stroke:#ae3743,color:#5a1520
    classDef logic fill:#deecff,stroke:#356fa5,color:#123454
    classDef width fill:#f0faf2,stroke:#72a37a,color:#176029,font-size:11px
```

#### sign_extend

Selects the I, S, B or J immediate layout and replicates the instruction sign bit to form a 32-bit value. For B and J offsets it restores the implicit low zero bit so the result can be added to a byte-addressed PC. [RTL](rtl/cpu/sign_extend.v#L4)

```mermaid
flowchart LR
    M["sign_extend · Immediate field assembly"]:::logic
    P1["In"]:::inputPin --- W1("32 bits"):::width --> M
    P2["ImmSrc"]:::inputPin --- W2("2 bits"):::width --> M
    M --- W3("32 bits"):::width --> P3["Imm_Ext"]:::outputPin
    classDef inputPin fill:#fff1ab,stroke:#9e7b00,color:#302600
    classDef outputPin fill:#ffdbdf,stroke:#ae3743,color:#5a1520
    classDef logic fill:#deecff,stroke:#356fa5,color:#123454
    classDef width fill:#f0faf2,stroke:#72a37a,color:#176029,font-size:11px
```

#### execute_cycle

Selects forwarded operands, chooses register or immediate for ALU input B, and registers the result and store data on advance. BEQ compares its forwarded operands directly. JALR uses the forwarded base plus immediate and clears target bit zero. [RTL](rtl/cpu/execute_cycle.v#L1)

```mermaid
flowchart LR
    M["execute_cycle · Forwarding → ALU → EX/MEM"]:::logic
    P1["enable, jalrE, clk"]:::inputPin --- W1("1 bit"):::width --> M
    P2["rst, RegWriteE, ALUSrcE"]:::inputPin --- W2("1 bit"):::width --> M
    P3["MemWriteE, BranchE, JumpE"]:::inputPin --- W3("1 bit"):::width --> M
    P4["RD1_E, RD2_E, PCE"]:::inputPin --- W4("32 bits"):::width --> M
    P5["PCPlus4E, Imm_Ext_E, ResultW"]:::inputPin --- W5("32 bits"):::width --> M
    P6["ALUResultM_E"]:::inputPin --- W6("32 bits"):::width --> M
    P7["ResultSrcE, ForwardAE, ForwardBE"]:::inputPin --- W7("2 bits"):::width --> M
    P8["ALUControlE"]:::inputPin --- W8("3 bits"):::width --> M
    P9["RS1_E, RS2_E, RD_E"]:::inputPin --- W9("5 bits"):::width --> M
    M --- W10("32 bits"):::width --> P10["ALUResultM, WriteDataM, PCTargetE"]:::outputPin
    M --- W11("32 bits"):::width --> P11["PCPlus4M"]:::outputPin
    M --- W12("5 bits"):::width --> P12["RD_M, RS1_E_H, RS2_E_H"]:::outputPin
    M --- W13("1 bit"):::width --> P13["RegWriteM, MemWriteM, PCSrcE"]:::outputPin
    M --- W14("2 bits"):::width --> P14["ResultSrcM"]:::outputPin
    classDef inputPin fill:#fff1ab,stroke:#9e7b00,color:#302600
    classDef outputPin fill:#ffdbdf,stroke:#ae3743,color:#5a1520
    classDef logic fill:#deecff,stroke:#356fa5,color:#123454
    classDef width fill:#f0faf2,stroke:#72a37a,color:#176029,font-size:11px
```

**Child modules** · [mux_3_by_1](#mux_3_by_1) × 2 · [mux](#mux) · [cpu_alu](#cpu_alu) · [pc_adder](#pc_adder)

#### mux

Selects a for s = 0 and b for s = 1. The core instantiates it both for fetch redirection and for the execute-stage ALU operand. [RTL](rtl/cpu/mux.v#L1)

```mermaid
flowchart LR
    M["mux · Two-input selector"]:::logic
    P1["a, b"]:::inputPin --- W1("32 bits"):::width --> M
    P2["s"]:::inputPin --- W2("1 bit"):::width --> M
    M --- W3("32 bits"):::width --> P3["c"]:::outputPin
    classDef inputPin fill:#fff1ab,stroke:#9e7b00,color:#302600
    classDef outputPin fill:#ffdbdf,stroke:#ae3743,color:#5a1520
    classDef logic fill:#deecff,stroke:#356fa5,color:#123454
    classDef width fill:#f0faf2,stroke:#72a37a,color:#176029,font-size:11px
```

#### mux_3_by_1

Selects a, b or c for select values 00, 01 or 10. Select 11 yields zero. Separate instances choose forwarded operands in EX and the result in WB. [RTL](rtl/cpu/mux.v#L14)

```mermaid
flowchart LR
    M["mux_3_by_1 · Three-input selector"]:::logic
    P1["a, b, c"]:::inputPin --- W1("32 bits"):::width --> M
    P2["s"]:::inputPin --- W2("2 bits"):::width --> M
    M --- W3("32 bits"):::width --> P3["d"]:::outputPin
    classDef inputPin fill:#fff1ab,stroke:#9e7b00,color:#302600
    classDef outputPin fill:#ffdbdf,stroke:#ae3743,color:#5a1520
    classDef logic fill:#deecff,stroke:#356fa5,color:#123454
    classDef width fill:#f0faf2,stroke:#72a37a,color:#176029,font-size:11px
```

#### cpu_alu

Computes add, subtract, AND, OR and a less-than result. Subtraction complements B and adds one. The zero flag supports branch equality. Less-than uses the subtraction sign bit, so signed-overflow cases require care. [RTL](rtl/cpu/alu.v#L4)

```mermaid
flowchart LR
    M["cpu_alu · Adder and logic result select"]:::logic
    P1["A, B"]:::inputPin --- W1("32 bits"):::width --> M
    P2["ALUControl"]:::inputPin --- W2("3 bits"):::width --> M
    M --- W3("32 bits"):::width --> P3["result"]:::outputPin
    M --- W4("1 bit"):::width --> P4["carry, zero, overflow"]:::outputPin
    M --- W5("1 bit"):::width --> P5["negative"]:::outputPin
    classDef inputPin fill:#fff1ab,stroke:#9e7b00,color:#302600
    classDef outputPin fill:#ffdbdf,stroke:#ae3743,color:#5a1520
    classDef logic fill:#deecff,stroke:#356fa5,color:#123454
    classDef width fill:#f0faf2,stroke:#72a37a,color:#176029,font-size:11px
```

#### hazard_unit

Compares each EX source ID with the MEM and WB destination IDs. An enabled nonzero MEM match takes priority over a WB match. Two independent select outputs control forwarding for operands A and B. [RTL](rtl/cpu/hazard_unit.v#L1)

```mermaid
flowchart LR
    M["hazard_unit · Source/destination comparison"]:::logic
    P1["rst, RegWriteW, RegWriteM"]:::inputPin --- W1("1 bit"):::width --> M
    P2["RS1_E, RS2_E, RD_M"]:::inputPin --- W2("5 bits"):::width --> M
    P3["RD_W"]:::inputPin --- W3("5 bits"):::width --> M
    M --- W4("2 bits"):::width --> P4["ForwardAE, ForwardBE"]:::outputPin
    classDef inputPin fill:#fff1ab,stroke:#9e7b00,color:#302600
    classDef outputPin fill:#ffdbdf,stroke:#ae3743,color:#5a1520
    classDef logic fill:#deecff,stroke:#356fa5,color:#123454
    classDef width fill:#f0faf2,stroke:#72a37a,color:#176029,font-size:11px
```

#### memory_cycle

On advance, captures the shared-bus read data together with the ALU result, destination ID, PC+4 and writeback controls. While the bus is waiting, the registers retain their values. The parent pipeline module issues the actual memory request. [RTL](rtl/cpu/memory_cycle.v#L1)

```mermaid
flowchart LR
    M["memory_cycle · MEM/WB registers"]:::logic
    P1["clk, rst, advance"]:::inputPin --- W1("1 bit"):::width --> M
    P2["RegWriteM, MemWriteM"]:::inputPin --- W2("1 bit"):::width --> M
    P3["read_data, ALUResultM, WriteDataM"]:::inputPin --- W3("32 bits"):::width --> M
    P4["PCPlus4M"]:::inputPin --- W4("32 bits"):::width --> M
    P5["ResultSrcM"]:::inputPin --- W5("2 bits"):::width --> M
    P6["RD_M"]:::inputPin --- W6("5 bits"):::width --> M
    M --- W7("1 bit"):::width --> P7["RegWriteW"]:::outputPin
    M --- W8("2 bits"):::width --> P8["ResultSrcW"]:::outputPin
    M --- W9("32 bits"):::width --> P9["ALUResultW, ReadDataW, PCPlus4W"]:::outputPin
    M --- W10("5 bits"):::width --> P10["RD_W"]:::outputPin
    classDef inputPin fill:#fff1ab,stroke:#9e7b00,color:#302600
    classDef outputPin fill:#ffdbdf,stroke:#ae3743,color:#5a1520
    classDef logic fill:#deecff,stroke:#356fa5,color:#123454
    classDef width fill:#f0faf2,stroke:#72a37a,color:#176029,font-size:11px
```

#### writeback_cycle

Selects ALUResultW, ReadDataW or PCPlus4W and drives ResultW combinationally. The destination ID and register-write enable travel alongside the data elsewhere in the pipeline. [RTL](rtl/cpu/writeback_cycle.v#L4)

```mermaid
flowchart LR
    M["writeback_cycle · ResultSrcW selects writeback"]:::logic
    P1["clk, rst, RegWriteW"]:::inputPin --- W1("1 bit"):::width --> M
    P2["ResultSrcW"]:::inputPin --- W2("2 bits"):::width --> M
    P3["RD_W"]:::inputPin --- W3("5 bits"):::width --> M
    P4["ALUResultW, ReadDataW, PCPlus4W"]:::inputPin --- W4("32 bits"):::width --> M
    M --- W5("32 bits"):::width --> P5["ResultW"]:::outputPin
    classDef inputPin fill:#fff1ab,stroke:#9e7b00,color:#302600
    classDef outputPin fill:#ffdbdf,stroke:#ae3743,color:#5a1520
    classDef logic fill:#deecff,stroke:#356fa5,color:#123454
    classDef width fill:#f0faf2,stroke:#72a37a,color:#176029,font-size:11px
```

**Child modules** · [mux_3_by_1](#mux_3_by_1)

### GPU modules

[gpu_top](#gpu_top) · [warp_scheduler](#warp_scheduler) · [gpu_instruction_memory](#gpu_instruction_memory) · [instruction_decoder](#instruction_decoder) · [gpu_main_decoder](#gpu_main_decoder) · [imm_gen](#imm_gen) · [reg_file_simt](#reg_file_simt) · [simt_alu](#simt_alu) · [gpu_alu](#gpu_alu) · [booth_multiplier](#booth_multiplier) · [non_restoring_divider_comb](#non_restoring_divider_comb) · [memory_scheduler](#memory_scheduler)

#### gpu_top

Uses the selected warp PC to fetch an instruction, decodes it and reads the lane operands. ALU results feed register writeback or become lane addresses for the memory scheduler. Returning loads use the second register write port. A jump or a satisfied branch redirects the warp PC. [RTL](rtl/gpu/gpu_top.sv#L1)

```mermaid
flowchart LR
    M["gpu_top · Warp fetch → lane execution → writeback"]:::logic
    P1["clk, rst, line_ready"]:::inputPin --- W1("1 bit"):::width --> M
    P2["line_rsp_valid"]:::inputPin --- W2("1 bit"):::width --> M
    P3["line_rdata"]:::inputPin --- W3("16 × 32 bits"):::width --> M
    M --- W4("1 bit"):::width --> P4["line_valid, line_write, done"]:::outputPin
    M --- W5("16 bits"):::width --> P5["line_addr, line_mask"]:::outputPin
    M --- W6("16 × 32 bits"):::width --> P6["line_wdata"]:::outputPin
    classDef inputPin fill:#fff1ab,stroke:#9e7b00,color:#302600
    classDef outputPin fill:#ffdbdf,stroke:#ae3743,color:#5a1520
    classDef logic fill:#deecff,stroke:#356fa5,color:#123454
    classDef width fill:#f0faf2,stroke:#72a37a,color:#176029,font-size:11px
```

**Child modules** · [warp_scheduler](#warp_scheduler) · [gpu_instruction_memory](#gpu_instruction_memory) · [instruction_decoder](#instruction_decoder) · [gpu_main_decoder](#gpu_main_decoder) · [imm_gen](#imm_gen) · [reg_file_simt](#reg_file_simt) · [simt_alu](#simt_alu) · [memory_scheduler](#memory_scheduler)

#### warp_scheduler

Stores a PC, active mask, stall bit and finished bit per warp. Reset starts the four warps at word addresses 0, 64, 128 and 192. A memory issue stalls its warp, a completion releases that warp, and round-robin selection skips stalled or halted warps. Done rises when all warps have halted. [RTL](rtl/gpu/warp_scheduler.sv#L1)

```mermaid
flowchart LR
    M["warp_scheduler · Per-warp PC and runnable state"]:::logic
    P1["clk, rst, mem_req"]:::inputPin --- W1("1 bit"):::width --> M
    P2["mem_done, halt, hold"]:::inputPin --- W2("1 bit"):::width --> M
    P3["redirect"]:::inputPin --- W3("1 bit"):::width --> M
    P4["warp_id_from_ms"]:::inputPin --- W4("2 bits"):::width --> M
    P5["pc_target"]:::inputPin --- W5("16 bits"):::width --> M
    M --- W6("2 bits"):::width --> P6["warp_id_to_ms, current_warp_id"]:::outputPin
    M --- W7("16 bits"):::width --> P7["warp_ready, warp_ready_mask"]:::outputPin
    M --- W8("1 bit"):::width --> P8["running, done"]:::outputPin
    classDef inputPin fill:#fff1ab,stroke:#9e7b00,color:#302600
    classDef outputPin fill:#ffdbdf,stroke:#ae3743,color:#5a1520
    classDef logic fill:#deecff,stroke:#356fa5,color:#123454
    classDef width fill:#f0faf2,stroke:#72a37a,color:#176029,font-size:11px
```

#### gpu_instruction_memory

Fetches a 32-bit GPU instruction using the low 15 bits of the word PC. Initialization fills 32,768 entries with the HALT encoding before loading the selected kernel image, so unfilled locations retain HALT. [RTL](rtl/gpu/instruction_memory.v#L1)

```mermaid
flowchart LR
    M["gpu_instruction_memory · Word-indexed kernel ROM"]:::logic
    P1["A"]:::inputPin --- W1("16 bits"):::width --> M
    M --- W2("32 bits"):::width --> P2["RD"]:::outputPin
    classDef inputPin fill:#fff1ab,stroke:#9e7b00,color:#302600
    classDef outputPin fill:#ffdbdf,stroke:#ae3743,color:#5a1520
    classDef logic fill:#deecff,stroke:#356fa5,color:#123454
    classDef width fill:#f0faf2,stroke:#72a37a,color:#176029,font-size:11px
```

#### instruction_decoder

Splits a GPU instruction into opcode, destination, two source register IDs and the low 16-bit immediate. This is a combinational bit slice. The main decoder interprets the opcode. [RTL](rtl/gpu/instruction_decoder.v#L1)

```mermaid
flowchart LR
    M["instruction_decoder · Instruction field split"]:::logic
    P1["instruction"]:::inputPin --- W1("32 bits"):::width --> M
    M --- W2("4 bits"):::width --> P2["opcode, rd, rs1"]:::outputPin
    M --- W3("4 bits"):::width --> P3["rs2"]:::outputPin
    M --- W4("16 bits"):::width --> P4["imm"]:::outputPin
    classDef inputPin fill:#fff1ab,stroke:#9e7b00,color:#302600
    classDef outputPin fill:#ffdbdf,stroke:#ae3743,color:#5a1520
    classDef logic fill:#deecff,stroke:#356fa5,color:#123454
    classDef width fill:#f0faf2,stroke:#72a37a,color:#176029,font-size:11px
```

#### gpu_main_decoder

Translates the four-bit opcode into register, memory, branch, jump and halt controls. ALUSrc and ALUControl select lane arithmetic. The memory controls also determine which instructions issue requests and which can write the ordinary ALU result. [RTL](rtl/gpu/main_decoder.v#L1)

```mermaid
flowchart LR
    M["gpu_main_decoder · GPU opcode-to-control logic"]:::logic
    P1["opcode"]:::inputPin --- W1("4 bits"):::width --> M
    M --- W2("1 bit"):::width --> P2["RegWrite, MemRead, MemWrite"]:::outputPin
    M --- W3("1 bit"):::width --> P3["ALUSrc, Branch, Jump"]:::outputPin
    M --- W4("1 bit"):::width --> P4["Halt"]:::outputPin
    M --- W5("4 bits"):::width --> P5["ALUControl"]:::outputPin
    M --- W6("2 bits"):::width --> P6["ResultSrc"]:::outputPin
    classDef inputPin fill:#fff1ab,stroke:#9e7b00,color:#302600
    classDef outputPin fill:#ffdbdf,stroke:#ae3743,color:#5a1520
    classDef logic fill:#deecff,stroke:#356fa5,color:#123454
    classDef width fill:#f0faf2,stroke:#72a37a,color:#176029,font-size:11px
```

#### imm_gen

Passes the 16-bit immediate unchanged in this SoC because DATA_WIDTH is 16. If configured wider, the RTL fills the extra high bits with ones. [RTL](rtl/gpu/imm_gen.v#L1)

```mermaid
flowchart LR
    M["imm_gen · Immediate sizing"]:::logic
    P1["imm"]:::inputPin --- W1("16 bits"):::width --> M
    M --- W2("16 bits"):::width --> P2["imm_out"]:::outputPin
    classDef inputPin fill:#fff1ab,stroke:#9e7b00,color:#302600
    classDef outputPin fill:#ffdbdf,stroke:#ae3743,color:#5a1520
    classDef logic fill:#deecff,stroke:#356fa5,color:#123454
    classDef width fill:#f0faf2,stroke:#72a37a,color:#176029,font-size:11px
```

#### reg_file_simt

Reads two operands for each lane in the selected warp. Register 0 reads zero and register 15 reads the lane ID. The ALU and returning loads have distinct write ports, each with its own warp, destination and active-lane mask. [RTL](rtl/gpu/reg_file_simt.sv#L1)

```mermaid
flowchart LR
    M["reg_file_simt · Warp × lane × register storage"]:::logic
    P1["clk, rst, reg_write"]:::inputPin --- W1("1 bit"):::width --> M
    P2["wb2_reg_write"]:::inputPin --- W2("1 bit"):::width --> M
    P3["rs1_addr, rs2_addr, rd_addr"]:::inputPin --- W3("4 bits"):::width --> M
    P4["wb2_rd_addr"]:::inputPin --- W4("4 bits"):::width --> M
    P5["read_warp_id, write_warp_id, wb2_warp_id"]:::inputPin --- W5("2 bits"):::width --> M
    P6["active_mask, wb2_active_mask"]:::inputPin --- W6("16 bits"):::width --> M
    P7["write_data"]:::inputPin --- W7("16 × 16 bits"):::width --> M
    P8["wb2_write_data"]:::inputPin --- W8("256 bits"):::width --> M
    M --- W9("16 × 16 bits"):::width --> P9["rs1_data, rs2_data"]:::outputPin
    classDef inputPin fill:#fff1ab,stroke:#9e7b00,color:#302600
    classDef outputPin fill:#ffdbdf,stroke:#ae3743,color:#5a1520
    classDef logic fill:#deecff,stroke:#356fa5,color:#123454
    classDef width fill:#f0faf2,stroke:#72a37a,color:#176029,font-size:11px
```

#### simt_alu

Broadcasts one four-bit operation to sixteen gpu_alu instances. Lane i consumes A[i] and B[i] and drives Result[i]. The wrapper exposes the result vector and leaves the individual lane status flags open. [RTL](rtl/gpu/simt_alu.sv#L1)

```mermaid
flowchart LR
    M["simt_alu · 16 parallel lane ALUs"]:::logic
    P1["A, B"]:::inputPin --- W1("16 × 16 bits"):::width --> M
    P2["ALUControl"]:::inputPin --- W2("4 bits"):::width --> M
    M --- W3("16 × 16 bits"):::width --> P3["Result"]:::outputPin
    classDef inputPin fill:#fff1ab,stroke:#9e7b00,color:#302600
    classDef outputPin fill:#ffdbdf,stroke:#ae3743,color:#5a1520
    classDef logic fill:#deecff,stroke:#356fa5,color:#123454
    classDef width fill:#f0faf2,stroke:#72a37a,color:#176029,font-size:11px
```

**Child modules** · [gpu_alu](#gpu_alu) × 16

#### gpu_alu

Each lane combines add/subtract and bitwise logic with a Booth multiplier and a combinational divider. ALUControl selects the result, including a product half, quotient or remainder. Divide-by-zero is a separate output at the lane boundary. [RTL](rtl/gpu/alu.v#L5)

```mermaid
flowchart LR
    M["gpu_alu · Lane arithmetic and result mux"]:::logic
    P1["A, B"]:::inputPin --- W1("16 bits"):::width --> M
    P2["ALUControl"]:::inputPin --- W2("4 bits"):::width --> M
    M --- W3("16 bits"):::width --> P3["result"]:::outputPin
    M --- W4("1 bit"):::width --> P4["carry, zero, overflow"]:::outputPin
    M --- W5("1 bit"):::width --> P5["negative, divide_by_zero"]:::outputPin
    classDef inputPin fill:#fff1ab,stroke:#9e7b00,color:#302600
    classDef outputPin fill:#ffdbdf,stroke:#ae3743,color:#5a1520
    classDef logic fill:#deecff,stroke:#356fa5,color:#123454
    classDef width fill:#f0faf2,stroke:#72a37a,color:#176029,font-size:11px
```

**Child modules** · [booth_multiplier](#booth_multiplier) · [non_restoring_divider_comb](#non_restoring_divider_comb)

#### booth_multiplier

Forms a double-width product from two signed operands. The combinational loop inspects the current and previous multiplier bits, conditionally adds or subtracts the multiplicand, then shifts the partial product. The lane ALU can select either half. [RTL](rtl/gpu/alu.v#L134)

```mermaid
flowchart LR
    M["booth_multiplier · Booth recoding and arithmetic shifts"]:::logic
    P1["multiplicand, multiplier"]:::inputPin --- W1("16 bits"):::width --> M
    M --- W2("32 bits"):::width --> P2["product"]:::outputPin
    classDef inputPin fill:#fff1ab,stroke:#9e7b00,color:#302600
    classDef outputPin fill:#ffdbdf,stroke:#ae3743,color:#5a1520
    classDef logic fill:#deecff,stroke:#356fa5,color:#123454
    classDef width fill:#f0faf2,stroke:#72a37a,color:#176029,font-size:11px
```

#### non_restoring_divider_comb

Runs a width-step combinational divide and corrects the final remainder. Signed mode takes operand magnitudes and reapplies quotient and remainder signs. A zero divisor raises divide_by_zero and leaves quotient and remainder at zero. [RTL](rtl/gpu/alu.v#L189)

```mermaid
flowchart LR
    M["non_restoring_divider_comb · Magnitude divide and sign correction"]:::logic
    P1["dividend, divisor"]:::inputPin --- W1("16 bits"):::width --> M
    P2["signed_mode"]:::inputPin --- W2("1 bit"):::width --> M
    M --- W3("16 bits"):::width --> P3["quotient, remainder"]:::outputPin
    M --- W4("1 bit"):::width --> P4["divide_by_zero"]:::outputPin
    classDef inputPin fill:#fff1ab,stroke:#9e7b00,color:#302600
    classDef outputPin fill:#ffdbdf,stroke:#ae3743,color:#5a1520
    classDef logic fill:#deecff,stroke:#356fa5,color:#123454
    classDef width fill:#f0faf2,stroke:#72a37a,color:#176029,font-size:11px
```

#### memory_scheduler

Queues warp requests with lane addresses, values, mask and destination. It picks an unfinished lane, groups active lanes on the same line and holds the line request until accepted. A load response is scattered back to the requesting lanes. Completion returns the warp ID after the request’s lines have been serviced. [RTL](rtl/gpu/memory_scheduler.sv#L1)

```mermaid
flowchart LR
    M["memory_scheduler · Queue → line request → lane completion"]:::logic
    P1["line_ready, line_rsp_valid, clk"]:::inputPin --- W1("1 bit"):::width --> M
    P2["rst, mem_req"]:::inputPin --- W2("1 bit"):::width --> M
    P3["request, lw_destination"]:::inputPin --- W3("4 bits"):::width --> M
    P4["active_mask"]:::inputPin --- W4("16 bits"):::width --> M
    P5["addr_in"]:::inputPin --- W5("16 × 16 bits"):::width --> M
    P6["sw_out, lw_line_in"]:::inputPin --- W6("16 × 32 bits"):::width --> M
    P7["warp_id_from_ws"]:::inputPin --- W7("2 bits"):::width --> M
    M --- W8("1 bit"):::width --> P8["line_valid, stall, mem_write"]:::outputPin
    M --- W9("1 bit"):::width --> P9["mem_done, lw_ready"]:::outputPin
    M --- W10("16 × 32 bits"):::width --> P10["lw_out, sw_line_out"]:::outputPin
    M --- W11("2 bits"):::width --> P11["warp_id_to_ws, lw_warp_id"]:::outputPin
    M --- W12("4 bits"):::width --> P12["lw_destination_out"]:::outputPin
    M --- W13("16 bits"):::width --> P13["addr_out, sw_word_mask"]:::outputPin
    classDef inputPin fill:#fff1ab,stroke:#9e7b00,color:#302600
    classDef outputPin fill:#ffdbdf,stroke:#ae3743,color:#5a1520
    classDef logic fill:#deecff,stroke:#356fa5,color:#123454
    classDef width fill:#f0faf2,stroke:#72a37a,color:#176029,font-size:11px
```
