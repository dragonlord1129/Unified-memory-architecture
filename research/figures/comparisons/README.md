# UMA benchmark figures

![Runtime remaining with shared SRAM](runtime.png)

![Scalar offload crossover](crossover.png)

![K24 implementation resources](area.png)

![Published open-source FPGA footprints](open-designs.png)

The first two figures use [measured RTL cycles](../../results/cycles.csv). The K24 comparison uses the [split](../../results/k24_split/area.rpt) and [UMA](../../results/k24_uma/area.rpt) routed addition builds. The cross-project figure uses the [XC7 UMA report](../../results/xc7/area.rpt).

FGPU has an OpenCL toolchain and configurable compute units. Table 2 reports approximately 30,000 LUTs for one compute unit on XC7Z045 without native floating point. [FGPU source](https://github.com/malkadi/FGPU) · [Al Kadi et al., ACM TRETS, 2018, Table 2](https://www.cse.unsw.edu.au/~cs4601/refs/papers/trets18alkadi.pdf#page=16)

The four-core Vortex configuration targets a Versal HBM device and supports floating-point computation. Its reported footprint is 132,397 LUTs. [Vortex source](https://github.com/vortexgpgpu/vortex) · [Guthmuller et al., RISC-V Summit Europe, 2025, Table 1](https://riscv-europe.org/summit/2025/media/proceedings/2025-05-14-RISC-V-Summit-Europe-P3.1.05-GUTHMULLER-abstract.pdf#page=2)

The external figures describe implementation size. A throughput or energy-efficiency ranking would require the same workloads, precision and measurement interval on all three designs.
