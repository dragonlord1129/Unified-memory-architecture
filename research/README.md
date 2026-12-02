# Shared versus private SRAM on the five-stage CPU

All three configurations execute firmware on the same RV32I-subset pipeline. In unified mode the CPU and GPU share sixteen banks (16 KiB). In split mode the CPU has 8 KiB of private words and the GPU has 8 KiB of banked storage. CPU loads and stores in the 0x2000–0x3FFF copy aperture access the GPU SRAM. Firmware copies the operands in, launches the same kernel as UMA, polls, then copies results back. The scalar baseline uses the CPU alone with 16 KiB. Its software multiplication tests multiplier bits and uses addition, since this particular CPU implements neither MUL nor a right shift.

## Cycle experiment

From the repository root:

```sh
python3 research/bench.py
```

This builds one Verilator model per architecture and runs the generated instruction images. The runner saves each pair of ROMs, the independently computed expected words and the simulator log in the build directory. Each test initializes its buffers with CPU instructions. The interval starts on the accepted CPU marker store after common initialization and ends on the accepted marker after results are available in host memory. It includes control, the GPU launch, status polling, and both copy directions for split memory. Final verification loads are counted separately. The checker compares every host result through the actual CPU response port, including untouched words for the sparse update.

Inputs use reproducible positive periodic sequences. For partial SIMD blocks, storage is rounded to sixteen words and only the logical elements are compared and transferred by split firmware. The kernels perform element-wise addition and products, 4×4 and 16×16 matrix products, a four-tap valid FIR, a valid 3×3 convolution (18×34 input to 16×32 output), and an update of every second word in a 1,024-word destination. The 16×16 kernel assigns a 1×16 output tile to each warp iteration, broadcasts A and reads a contiguous row of B. The specialized GPU code is generated ahead of time. Kernel instruction ROM size and preprocessing cost are outside the measured interval.

| Workload | SRAM bytes used | Scalar cycles | Split + copy cycles | UMA cycles | Scalar / UMA | Split / UMA |
|---|---:|---:|---:|---:|---:|---:|
| add (1) | 192 | 24 | 112 | 61 | 0.39× | 1.84× |
| add (16) | 192 | 294 | 647 | 61 | 4.82× | 10.61× |
| dot (16) | 192 | 501 | 647 | 61 | 8.21× | 10.61× |
| mat4 (4) | 192 | 1,470 | 1,437 | 1,002 | 1.47× | 1.43× |
| mat16 (16) | 3,072 | 85,863 | 13,498 | 5,301 | 16.20× | 2.55× |
| fir (512) | 4,124 | 43,528 | 15,165 | 2,927 | 14.87× | 5.18× |
| conv (512) | 4,532 | 98,952 | 19,449 | 6,152 | 16.08× | 3.16× |
| stride (512) | 6,144 | 8,712 | 31,782 | 1,157 | 7.53× | 27.47× |

| UMA workload | Enabled / issued lanes | Enabled lane-issues / busy slots | Store word density | CPU / GPU wait cycles | CPU / GPU lost grants |
|---|---:|---:|---:|---:|---:|
| mat16 | 16960/16960 | 20.1% | 256/256 | 0 / 1033 | 0 / 508 |
| fir | 9280/9280 | 20.0% | 512/1024 | 16 / 143 | 0 / 63 |
| conv | 19520/19520 | 19.9% | 512/1024 | 41 / 304 | 0 / 133 |
| stride | 2624/2624 | 14.4% | 512/1024 | 16 / 106 | 0 / 45 |

Across all tested addition lengths, including every integer from 1 through 17, UMA already beats CPU copying at one logical output. No change of winner was observed for that comparison. Against scalar execution, the first winning length is **four elements** (78 scalar cycles versus 61 UMA). At three elements the scalar core wins (60 versus 61). These bounds apply to the supplied polling loop, copied buffer layout, firmware and CPU copy policy. A burst DMA engine or overlapping multiple jobs would be a different experiment.

All masks are enabled in this ISA configuration, so enabled lanes per issued non-HALT warp instruction alone would misleadingly suggest full utilization. The busy-slot column divides lane-issues by 16 times the GPU busy cycles and includes memory waits. It counts branches and replicated work as lane-issues. Store density counts enabled SRAM words per accepted GPU store line. Read line masks do not describe read membership in this RTL. The wait counters count valid-without-ready cycles; lost grants count simultaneous requests where the other client won arbitration for the same SRAM. CPU status MMIO is excluded. See [all raw counters](results/cycles.csv) and [monitor](benchmark_tb.sv).

## Routed area and clock limits

| Device / configuration | LUTs (including LUTRAM) | Registers | BRAM tiles | DSPs | Build clock | Worst setup / hold slack at build clock | Last passing / first failing MHz |
|---|---:|---:|---:|---:|---:|---:|---:|
| K24 scalar | 460 (40 LUTRAM) | 387 | 4 | 0 | 100 MHz | +4.498 / +0.021 ns | 181 / 182 |
| K24 split + CPU copies | 11,341 (1,064 LUTRAM) | 7,820 | 2 | 0 | 100 MHz | +3.332 / +0.016 ns | 149 / 150 |
| K24 UMA | 10,333 (40 LUTRAM) | 7,305 | 8 | 0 | 100 MHz | +3.634 / +0.011 ns | 157 / 158 |
| XC7Z020 UMA | 10,862 | 7,298 | 8 | 0 | 105 MHz | +0.111 / +0.052 ns | 106 / 107 |

At equal logical data capacity on K24, UMA saved **1,008 LUTs (8.89%) and 515 registers (6.59%)** relative to the split design. It used **six additional block-RAM tiles**. Vivado mapped much of the split configuration’s shallower banked memory to distributed RAM. The savings therefore depend on which FPGA resource limits the design. Each architecture includes its selected CPU firmware. The two accelerator configurations share the GPU image. Synthesis can specialize logic against that ROM, so use these area and frequency figures for the measured addition builds. All four runs reported zero routing errors. [Scalar reports](results/k24_scalar) · [Split reports](results/k24_split) · [UMA K24 reports](results/k24_uma) · [UMA Zynq-7000 reports](results/xc7)

The coalescer now latches the selected queue entry before comparing lane addresses. For stores, the membership register separates line selection from word steering. An intermediate XC7 route exposed a new limiting path from banked SRAM through CPU forwarding and branch logic. The final CPU captures a returned load before forwarding and compares BEQ operands directly. The cycle comparisons above use that same revised CPU in all three modes. In the final XC7 addition build the worst path starts at the warp-ID register and ends in the GPU register file.

The four CPU pipeline-stage register banks use synchronous reset. The final XC7 routed DRC report has no REQP-1840 violations. Physical board bring-up remains open: NSTD-1 and UCIO-1 identify missing electrical standards and pin locations for the standalone top; the XC7 build also reports ZPS7-1. A board-qualified wrapper is required before programming hardware. [XC7 design-rule report](results/xc7/drc.rpt)

## FPGA reproduction

Source the Vivado 2025.2 environment, use an output directory without spaces, and run each build separately. The K24 builds use matched 16-element addition with the measured host firmware for each architecture. The XC7 build uses the shipped, self-checking addition program for timing validation.

```sh
repo="$PWD"
out="$HOME/UMA_Vivado_K24/research/reproduction"
for experiment in xc7 k24_uma k24_split k24_scalar; do
  bash research/physical.sh "$out" "$experiment" || break
done
(cd "$out/xc7" && bash "$repo/research/timing_power.sh")
```

The timing sweep reuses one placed and routed checkpoint, checks both setup and hold, and bisects the internal clock in 1 MHz steps. A passing frequency is a feasible frequency for that routed layout. The adjacent failing point bounds that layout’s internal setup/hold limit. Re-running place and route with different constraints or seeds can produce other limits. The 50 MHz activity window begins at the first rising busy output and ends at the first rising done output. Reaching a second launch requires successful firmware readback of every first-launch result. The timing bench also requires completion of the second launch with fault clear. For this window one operation is one of the 16 useful output additions.

## Post-implementation timing simulation

The first maximum-delay XC7 simulation at 50 MHz accepted the SDF annotation but timed out at 50 µs. A trace found that the external `busy` port changed from zero to unknown at 1,921.192 ns during CPU initialization. The testbench now requires definite logic levels for both launches. The independently validated functional-netlist result below measures the same firmware and placement without SDF path delays. [First timing simulation transcript](results/xc7/timing_attempt.txt)

## Power from the routed netlist

The XC7 routed functional netlist executed both launches at 50 MHz. Its first 16-element addition took 820 ns. The CPU then verified all 16 words and issued the second launch, which finished with the fault pin clear. Vivado matched 13,603 of 22,586 design nets (60%) from the resulting SAIF and gave the estimate High confidence. The routed functional simulation uses primitive behavior without SDF path delays, so its switching trace omits delay-dependent glitches. The power values are device estimates for the busy window.

| XC7 routed functional activity | Power | Energy per useful addition |
|---|---:|---:|
| Dynamic | 26 mW | ≈1,330 pJ |
| Device static | 105 mW | ≈5,380 pJ |
| Total on-chip | 131 mW | ≈6,710 pJ |

Energy equals power in mW multiplied by 820 ns and divided by 16 outputs. To reproduce, create a fresh output directory containing a link named `routed.dcp` to the XC7 checkpoint and run `bash "$repo/research/netlist_power.sh"` there. [Routed functional power report](results/xc7/functional_activity_power.rpt) · [Simulation and SAIF match count](results/xc7/functional_activity.txt)

## Power with RTL switching activity

For a reproducible second estimate, simulate the same two-launch firmware at RTL and annotate that activity onto the XC7 routed checkpoint. The first launch used 820 ns (41 clocks at 50 MHz) for 16 useful additions. Common input initialization and firmware verification lie outside that window. The RTL trace matched 709 of 22,586 routed nets (3%). Vivado estimated the remaining activity probabilistically, rated overall confidence Medium and issued a high-fanout reset activity advisory. Its 25 mW dynamic, 105 mW static and 130 mW total estimates imply approximately 1,280 pJ/add dynamic and 6,660 pJ/add including static power. These figures cover the entire chip during that interval. [Power report](results/xc7/rtl_activity_power.rpt) · [Activity interval and match count](results/xc7/rtl_activity.txt)

To reproduce this estimate after building the XC7 checkpoint:

```sh
mkdir -p "$out/rtl_activity"
(cd "$out/rtl_activity" && ln -sf "$out/xc7/routed.dcp" routed.dcp && bash "$repo/research/rtl_power.sh")
```

## Research claims and remaining experiments

The regression includes 84 architecture/workload/size combinations and 10,443 checked host readbacks. The system UVM tests separately check restart behavior, randomized input images and detection of an intentionally wrong kernel. [Cycle measurements](results/cycles.csv) · [Regression transcript](results/regression.txt)

A paper can report the measured scalar crossover, the cost of CPU-mediated copies and the K24 LUT/BRAM trade-off. To generalize those findings, compare burst DMA with overlapping transfer and compute, test several input distributions and strides, repeat implementation with multiple placement seeds and hold the instruction memory implementation constant across workloads. For physical energy comparisons, run each baseline on the same board and clock, measure idle and active rails, and report both accelerator-only and host-visible intervals.
