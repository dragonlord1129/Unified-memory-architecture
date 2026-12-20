# Post-route FIR results at 100 MHz

| Schedule | Clock cycles | Execution (µs) | Verified words | Timing violations |
|---|---:|---:|---:|---:|
| [Global UMA](uma.txt) | 2,839 | 28.39 | 512/512 | 0 |
| [Serial DMA](serial.txt) | 5,143 | 51.43 | 512/512 | 0 |
| [Overlapping DMA](overlap.txt) | 3,603 | 36.03 | 512/512 | 0 |

## Suggested results paragraph for IEEE Embedded Systems Letters

We implemented three firmware configurations of a RISC-V–SIMT system on the Kria K24 target using Vivado 2025.2. At a common 100 MHz clock, maximum-delay post-route simulation of four 128-output FIR jobs reproduced all 1,536 reference values and the RTL execution intervals. Double buffering reduced serial DMA execution time by 29.9% (5,143 to 3,603 cycles). Global UMA reduced this interval by another 21.2% (2,839 cycles), using 18,543 LUTs and 8 BRAM tiles, compared with 20,728 LUTs and 2 tiles for the overlapping configuration. The measured interval includes launch, polling and required data movement. It excludes input initialization and final validation.

All three routes met 100 MHz internal timing. XSim used default pulse filtering, which may suppress short glitches. These are internal-clock simulations of one launch per job. The reuse crossover remains an RTL result. No board measurements are included.

[Method and constraints](README.md) · [Combined measurements](summary.csv)
