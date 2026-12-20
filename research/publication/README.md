# Shared SRAM in a small RV32I–SIMT system

## Results

At equal 16 KiB logical data capacity, replacing private buffers and scalar CPU copies with shared SRAM reduced host-visible execution time by **60.7–96.4%** on four integer kernels. The effect depends on the balance between copying and computation. A strided update changed from slower than scalar execution to faster than scalar execution; the matrix product spent most of its shared-memory runtime executing on the GPU.

| Workload | Data footprint (bytes) | Scalar cycles | Split cycles | UMA cycles | Split / UMA | GPU-busy cycles, split → UMA |
|---|---:|---:|---:|---:|---:|---:|
| 16 × 16 matrix multiply | 3,072 | 85,863 | 13,498 | 5,301 | 2.55× | 4,248 → 5,281 |
| Four-tap FIR, 512 outputs | 4,124 | 43,528 | 15,165 | 2,927 | 5.18× | 2,760 → 2,903 |
| 3 × 3 cross-correlation, 512 outputs | 4,532 | 98,952 | 19,449 | 6,152 | 3.16× | 5,824 → 6,128 |
| 512 strided updates | 6,144 | 8,712 | 31,782 | 1,157 | 27.47× | 1,031 → 1,137 |

![Host-visible speedup and GPU-busy versus idle cycle counts](fig1-kernels.png)

**Figure 1. End-to-end latency and its decomposition.** (a) Each point divides the indicated baseline's execution cycles by UMA cycles for the same workload. The dotted line marks parity. (b) Each bar covers the measured host interval. Solid segments count cycles with GPU busy asserted. Hatched segments count all other timed cycles, including host copies and control. For matrix multiplication the nonbusy interval fell from 9,250 to 20 cycles, while GPU-busy time rose by 1,033 cycles. This yields a net saving of 8,197 cycles. The split firmware executed 768 CPU transactions through its copy window for this kernel. The busy/idle counters do not attribute every nonbusy cycle to copying. [PDF](fig1-kernels.pdf) · [SVG](fig1-kernels.svg) · [Counter definitions](../benchmark_tb.sv)

![Full vector-addition sweep and linear close-up at the offload crossover](fig2-scaling.png)

**Figure 2. Vector-addition granularity.** Panel (a) plots the 22 measured lengths from 1 to 512 with logarithmic axes. Lines connect sampled lengths. Panel (b) enlarges the first eight lengths on linear axes. At three elements scalar execution wins by one cycle (60 versus 61). At four, UMA wins by 17 cycles (61 versus 78). The crossover belongs to this firmware, polling loop, input layout and SIMD width. [PDF](fig2-scaling.pdf) · [SVG](fig2-scaling.svg) · [Raw cycles](../results/cycles.csv)

![Routed K24 resources and timing sweep endpoints](fig3-k24.png)

**Figure 3. Area and clock trade-offs on Kria K24.** Panel (a) normalizes each resource count to the available capacity for that resource on the same device. The UMA and split addition builds used 10,333 versus 11,341 LUTs, 7,305 versus 7,820 registers and eight versus two BRAM tiles. Panel (b) gives the highest passing frequency (solid) and lowest failing frequency (open) in each fixed-route sweep. Passing requires nonnegative setup and hold slack. Each pair describes a single implementation; variation across placement seeds remains unmeasured. [PDF](fig3-k24.pdf) · [SVG](fig3-k24.svg) · [Vivado reports](../results)

![Absolute LUT counts of the XC7 UMA SoC and two published open-source GPU builds](fig4-published.png)

**Figure 4. Published implementation footprints.** The project’s integer UMA SoC used 10,862 LUTs on XC7Z020. Al Kadi et al. report about 30,000 LUTs for one FGPU compute unit without native floating point on XC7Z045. Guthmuller et al. report 132,397 LUTs for a four-core FP32-capable Vortex build on Versal XCV80. These are absolute configuration-specific counts. Differences in FPGA family, arithmetic, memory and system boundary preclude a throughput-per-area ranking from this figure. [PDF](fig4-published.pdf) · [SVG](fig4-published.svg) · [FGPU, TRETS 2018, Table 2](https://www.cse.unsw.edu.au/~cs4601/refs/papers/trets18alkadi.pdf#page=16) · [Vortex, RISC-V Summit Europe 2025, Table 1](https://riscv-europe.org/summit/2025/media/proceedings/2025-05-14-RISC-V-Summit-Europe-P3.1.05-GUTHMULLER-abstract.pdf#page=2)

## Experimental scope and replication

The CPU initializes data in all modes. Timing starts after common initialization, includes kernel launch, polling and required copies, and ends when results reside in host memory. Verification loads occur afterward. The scalar baseline uses software multiplication; the split baseline uses CPU copy loops. Cycle speedups assume a common clock. The K24 area and timing data come from matched addition implementations, which can be specialized by synthesis against their instruction images.

A fresh Verilator 5.020 run on the RTL at commit `795149c` reproduced all 84 records, including 10,443 checked words. Its CSV matched the archived file byte for byte (SHA-256 `a6186669c10cbab12cb3dc94bc574cdce6d93050ee8e13ab956d6e5551fac5f8`). Cycle counts are deterministic for these fixed inputs. Repeating them checks reproducibility; it does not estimate variability across inputs, boards or implementation seeds.

Run from the repository root with Verilator and the benchmark build tools installed. The plotter uses Python, NumPy and Matplotlib and reads the checked-in measurements.

```sh
python3 research/bench.py --build /tmp/uma-paper-build --results /tmp/uma-paper-cycles.csv
cmp research/results/cycles.csv /tmp/uma-paper-cycles.csv
python3 research/publication/plot.py
```

For a manuscript, use the vector PDFs or SVGs at their native two-column width (7.16 inches). The PNGs are 320 dpi previews. The evidence supports a latency and FPGA-resource trade-off against the implemented baselines. Physical power savings, performance against burst DMA, and cross-project throughput remain open. The XC7 routed functional simulation passed; successful SDF execution and on-board validation remain outstanding. [Extended discussion, power estimates and validation evidence](../architecture-results.md)
