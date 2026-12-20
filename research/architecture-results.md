# What shared SRAM changes in a small CPU–GPU system

[Manuscript figures, vector downloads and replicated measurements](publication/README.md)

[Follow the CPU, GPU and SRAM data paths in the illustrated architecture guide.](../report/architecture/README.md)

## Findings

Sharing data memory changes which processor finishes a job first. For 512 strided updates, the scalar CPU took **8,712 cycles**. Giving the work to the GPU with private buffers increased that to **31,782 cycles**. Giving the same GPU direct access to the CPU-initialized buffer reduced it to **1,157 cycles**. Across four edge kernels, sharing SRAM cut host-visible execution time by **61–96%** relative to the split-memory GPU at a common clock. On Kria K24 the shared design also saved logic, used more block RAM, and met a higher internal clock on the measured route. [Raw measurements](results/cycles.csv) · [FPGA implementation reports](results)

## Why the comparison isolates the memory choice

All three variants contain the same five-stage RV32I-subset CPU and 16 KiB of logical data storage. In the scalar build the CPU executes the entire kernel. In the split build the CPU and GPU each own 8 KiB. CPU firmware copies inputs through a window into GPU SRAM, launches the kernel, polls for completion and copies results back. In UMA, sixteen interleaved banks hold a single 16 KiB buffer space. The CPU writes the inputs once and the GPU accesses the same words through a masked 16-word line interface. Software still synchronizes at launch and completion. The architecture supplies explicitly shared on-chip storage without requiring cache coherence or virtual memory. [SoC](../rtl/uma_soc.sv) · [Shared banks](../rtl/shared_sram.sv) · [Split SRAM](../rtl/split_sram.sv)

Timing starts after common CPU initialization and ends when the results are available in host memory. It includes launch, polling and copies. Verification runs afterward. Ratios against the split GPU principally measure the memory-system choice, including its arbitration cost. Ratios against scalar execution also include SIMD parallelism and differences in arithmetic support. In particular, the scalar firmware implements multiplication in software. The split comparison uses CPU copy loops. [Firmware](firmware.py) · [Measurement protocol](README.md#cycle-experiment)

## Latency, throughput and data movement

| Workload | Scalar cycles | Split cycles | UMA cycles | Speedup over scalar | Speedup over split | CPU copy-window words eliminated |
|---|---:|---:|---:|---:|---:|---:|
| 16 × 16 tiled matrix multiplication | 85,863 | 13,498 | 5,301 | 16.20× | 2.55× | 768 |
| Four-tap FIR, 512 outputs | 43,528 | 15,165 | 2,927 | 14.87× | 5.18× | 1,031 |
| 3 × 3 cross-correlation, 512 outputs | 98,952 | 19,449 | 6,152 | 16.08× | 3.16× | 1,133 |
| 512 strided updates to 1,024 words | 8,712 | 31,782 | 1,157 | 7.53× | 27.47× | 2,560 |

Each eliminated word is one 32-bit CPU transaction through the split GPU-memory window. For the strided update this totals **10,240 bytes** through that window. UMA still performs the GPU reads and masked stores required by the algorithm. For fixed job size, outputs per timed cycle improve in proportion to the reported speedup. FIR, for example, rises from **0.0338 to 0.1749 output samples per cycle**. These are single-job averages including host overhead. Continuous-stream throughput would require a sustained multi-job measurement. [Counters](results/cycles.csv) · [Counter implementation](benchmark_tb.sv)

![Fraction of split-memory execution time consumed by UMA across the four workloads](figures/comparisons/runtime.png)

**When does offload pay?** Three vector additions take 60 cycles on the CPU and 61 on UMA. Four take 78 and 61, respectively. The first group of up to sixteen elements fits one SIMD width, so adding one more element can cost the scalar loop another iteration while leaving GPU launch cost unchanged. UMA already beats the split GPU at one element (61 versus 112 cycles). Buffer size, polling policy and transfer engine determine how these boundaries move. [Size sweep](results/cycles.csv)

![Clock cycles for vector addition near the scalar-to-GPU crossover](figures/comparisons/crossover.png)

## GPU utilization and the price of sharing

The strided kernel had the largest host-visible gain and the lowest measured busy-slot utilization. All sixteen lanes were enabled on issued instructions, yet only **14.4%** of available lane slots during GPU busy cycles issued work. The matrix, FIR and cross-correlation workloads reached **19.9–20.1%**. Matrix stores filled every available word position. The other three kernels filled half on average. Eliminating host copies can deliver a large benefit even while instruction issue and memory access leave lanes idle. [Utilization definitions and per-kernel counters](README.md#cycle-experiment)

Private SRAM can give the GPU faster access during computation. Matrix multiplication spent **4,248 GPU-busy cycles** with split memory and **5,281** with UMA. In UMA, the GPU waited 1,033 cycles with a valid request and lost 508 arbitration decisions. Despite that cost, the complete matrix job saved **8,197 cycles**. This distinction matters when evaluating a future DMA baseline that could overlap copying with computation. [Cycle and arbitration counters](results/cycles.csv)

## FPGA resources and timing

| Kria K24 addition build | LUTs | Registers | BRAM tiles | DSPs | Highest passing internal clock on fixed route |
|---|---:|---:|---:|---:|---:|
| Scalar CPU | 460 | 387 | 4 | 0 | 181 MHz |
| Split GPU + CPU copies | 11,341 | 7,820 | 2 | 0 | 149 MHz |
| UMA CPU + GPU | 10,333 | 7,305 | 8 | 0 | 157 MHz |

At equal logical capacity, UMA saved **1,008 LUTs (8.89%)** and **515 registers (6.59%)** over split memory. The cost was **six more block RAM tiles**. Vivado mapped the shallower split memories partly to distributed RAM, using 1,064 LUTs as memory versus 40 in UMA. On K24, the resulting UMA build occupies **14.64% of LUTs, 5.18% of registers and 3.70% of BRAM tiles**. The scalar implementation remains the smallest option. [Split utilization](results/k24_split/area.rpt) · [UMA utilization](results/k24_uma/area.rpt)

![LUT, register and block RAM counts for matched K24 implementations](figures/comparisons/area.png)

The K24 UMA route passed at **157 MHz** and failed at 158 MHz. The split route passed at **149 MHz** and failed at 150 MHz. The 8 MHz difference is a **5.4% higher passing frequency** on these particular layouts. On XC7Z020 the UMA build closed at its **105 MHz target** with +0.111 ns setup and +0.052 ns hold slack. Staging the GPU queue read and store packing, registering returned CPU loads and simplifying BEQ comparison shortened combinational paths. The final CPU changes apply to every baseline. Firmware specialization, device choice and placement affect these figures. [K24 sweeps](README.md#routed-area-and-clock-limits) · [XC7 timing](results/xc7/timing.rpt)

## Power, energy and validation

For sixteen useful additions, the routed XC7 functional netlist spent **820 ns** busy at 50 MHz. SAIF activity matched 13,603 of 22,586 routed nets (60%). Vivado estimated **26 mW dynamic**, **105 mW static** and **131 mW total on-chip**. Multiplying by the active interval and dividing by sixteen gives approximately **1,330 pJ dynamic** and **6,710 pJ total per addition**. This scope excludes host initialization and readback. A relative energy-saving claim requires equivalent split and scalar measurements over the same interval. Board rail power is still unmeasured. [Power report](results/xc7/functional_activity_power.rpt) · [Activity trace summary](results/xc7/functional_activity.txt)

The benchmark exercised **84 cases** and checked **10,443 CPU readbacks**, including untouched words in the sparse destination. UVM tests also exercised restart and detected a deliberately wrong GPU program. The routed functional netlist completed two launches with a firmware check of the first sixteen results. Synchronous reset removed REQP-1840 from the final XC7 DRC. Board pin and electrical constraints remain open. The first SDF-annotated run timed out after the busy signal became unknown, so validation with routed delays and physical board execution are still open. [Regression](results/regression.txt) · [DRC](results/xc7/drc.rpt) · [SDF transcript](results/xc7/timing_attempt.txt)

## Position among open-source FPGA GPUs and published research

![Absolute FPGA lookup-table footprints for UMA, FGPU and Vortex](figures/comparisons/open-designs.png)

| Implementation | Configuration and target | Reported LUTs | Interpretation |
|---|---|---:|---|
| This UMA | RV32I-subset CPU, 16-lane integer GPU and shared SRAM on XC7Z020 | 10,862 | Routed self-checking addition build. [Resource report](results/xc7/area.rpt) |
| FGPU | One compute unit without native floating point on XC7Z045 | ≈30,000 | Closest FPGA-family reference. FGPU offers a configurable OpenCL-programmable compute architecture. [Open source](https://github.com/malkadi/FGPU) · [Al Kadi et al., TRETS 2018, Table 2](https://www.cse.unsw.edu.au/~cs4601/refs/papers/trets18alkadi.pdf#page=16) |
| Vortex | Four cores with FP32 support on Versal HBM XCV80 | 132,397 | A larger compute and memory target. The authors report 300 MHz for this configuration. [Open source](https://github.com/vortexgpgpu/vortex) · [Guthmuller et al., RISC-V Summit Europe 2025, Table 1](https://riscv-europe.org/summit/2025/media/proceedings/2025-05-14-RISC-V-Summit-Europe-P3.1.05-GUTHMULLER-abstract.pdf#page=2) |

These published counts position UMA as a compact integer system. The builds differ in device, feature set and included logic. A cross-project ranking in performance per LUT or joules per output requires common precision, workload, target and timing boundaries.

Two memory-sharing studies help interpret the performance result. **Hetero-Mark** reports that copying consumed 97.64% of FIR runtime with explicit copies and 4.17% with unified memory. Our FIR measurement answers a complementary question: the entire timed job fell from 15,165 to 2,927 cycles. **Sadri et al.** reported a 1.2× image-filter speedup using the Zynq accelerator coherency port over the high-performance port. Both paths in their comparison use hardware interfaces, making their study particularly relevant to testing how much of our 3.16× cross-correlation gain survives an efficient DMA baseline. [Hetero-Mark](https://www.researchgate.net/publication/309206460_Hetero-Mark_A_Benchmark_Suite_for_CPU-GPU_Collaborative_Computing) · [Sadri et al., 2013](https://cris.unibo.it/handle/11585/307125)

## Experiments that would strengthen the paper

1. Add burst DMA and double buffering to split SRAM. Sweep job size, reuse and stride to locate the crossover when transfers can overlap GPU work.
2. Run matched arithmetic precision and input data on FGPU or Vortex. Report host-visible latency, outputs per second, LUTs, BRAM and energy at a shared clock on a common target where feasible.
3. Close board constraints, resolve the timing-simulation failure and verify output on a board. Measure idle and active rail energy for all three local architectures over both the GPU-busy and complete host-visible intervals.
4. Repeat placement with multiple seeds and vary data patterns beyond the current positive periodic inputs. Report the distribution of timing and contention alongside the cycle measurements.
