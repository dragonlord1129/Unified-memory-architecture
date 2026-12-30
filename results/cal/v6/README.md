# Centered-difference crossover on the KD240

[Executed PYNQ notebook](KD240_Crossover.ipynb) · [Measurements](capture/gaps.csv) · [Timing and utilization](implementation.csv) · [Reproduction instructions](../../../research/cal/v6/)

The two architectures ran four 80-word jobs per batch, with 30 trials per condition at 99.999 MHz. The three images passed 360 batches and checked 115,200 output words. Times below count FPGA cycles between firmware markers. Positive DMA minus shared gaps favor sharing.

| Launches | Shared SRAM | DMA | Adjacent prediction | Odd prediction | Measured gap |
|---:|---:|---:|---:|---:|---:|
| 67 | 70,207 | 70,243 | +100 | +36 | +36 |
| 68 | 71,255 | 71,230 | +41 | −24 | −25 |
| 69 | 72,303 | 72,219 | −18 | −84 | −84 |

The [three routed designs](routed/) compare precise single-port sharing against split DMA. The separate dual-port tests ran in RTL simulation only. The root CSVs give the equal-spacing runs. The [sensitivity sweep](slow/) adds one cycle to each shared port's minimum grant interval. The [host timings](cost/) measure offline selection in Verilator.
