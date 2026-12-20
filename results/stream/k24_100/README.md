# 100 MHz K24 FIR implementation

[Verified results and IEEE ESL paragraph](results.md) · [Measurements](summary.csv)

At 100 MHz, maximum-delay post-route simulation verified all 1,536 FIR outputs with zero reported timing violations. Global UMA took 28.39 µs, serial DMA 51.43 µs and overlapping DMA 36.03 µs. These intervals exclude initialization and final validation.

The three optimized designs meet a 10 ns internal clock on the Kria K24 target (xck24-ubva530-2LV-c, Vivado 2025.2). Vivado synthesized, placed and routed each firmware configuration independently. No path exceptions, clock relaxation or extra pipeline cycles were used.

| Configuration | Previous 100 MHz setup (ns) | New setup (ns) | Hold (ns) | Routed LUTs | FFs | BRAM tiles | DSP48E2 |
|---|---:|---:|---:|---:|---:|---:|---:|
| Global UMA | −11.559 | +0.798 | +0.019 | 18,543 | 11,425 | 8 | 16 |
| Serial DMA | −11.116 | +1.002 | +0.040 | 20,718 | 12,204 | 2 | 16 |
| Overlapping DMA | −12.071 | +1.196 | +0.012 | 20,728 | 12,204 | 2 | 16 |

[Synthesis and route data](static.csv) · [Previous implementation](../k24/README.md)

## Datapath change

The original lane synthesized a combinational divider even though gpu_main_decoder never selected DIV or REM. The old worst paths went through this logic. The integrated GPU now selects a lane implementing just the six reachable ALU operations. Load/store addressing and branch comparison retain their existing add and subtract operations. Multiplication uses the low 16 bits of the product, which agree for signed and unsigned operands modulo 65,536. Each lane uses one inferred DSP block. Standalone users of the full ALU retain their original operations, including division. Future ISA extensions must update the compact lane and decoder test together.

The FIR CPU, GPU and reference images match the previous builds byte for byte. The new worst setup paths pass through the multiplier DSPs. Routed LUT counts fell by 10,699, 10,818 and 10,808 respectively at a cost of 16 DSPs per implementation. These changes combine specialization, multiplier mapping and a new placement. They do not isolate the cost of the divider alone. Serial and overlapping DMA are two firmware schedules on the same split-memory RTL. ROM specialization can change mapped resources.

## Checks and scope

The decoder test compares both lane implementations for every opcode over 36 boundary pairs and 1,024 pseudorandom operand pairs. The 348 primary, 20 boundary and 82 transfer-study RTL runs reproduced the seven archived CSV files byte for byte. The routed workload uses four independent four-tap FIR jobs with 128 outputs each, status polling and one launch per job. The reuse sweep and crossover remain RTL experiments.

The implementation reports show zero routing errors and +4.238 ns minimum pulse-width slack in each build. Hold slack is positive but small. These are single-placement internal timing results. UCIO-1 and NSTD-1 remain because the standalone top has no carrier-board pin assignments or I/O standards. No bitstream, board I/O closure, on-board frequency or energy result is claimed.

## Reproduction

With Vivado 2025.2 and XSim on PATH, run `make lane-isa lint test`, then `make stream-study stream-k24` from the checkout in a graphical session. Full reports and checkpoints are under `build/stream/k24_100/<mode>` for uma, serial and overlap. The study used one synthesis worker, four implementation threads and three XSim compilation workers. The command-line target runs the modes sequentially to reduce peak memory. Set SIM_THREADS=3 to match the elaboration setting.

The timing test uses a 5 ns half-period and maximum-delay SDF with XSim default pulse filtering and timing checks enabled. Short glitches may be filtered. The testbench checks CPU writeback, completion, fault status and marker separation. An independent VCD pass checks the 10,000 ps internal clock, CPU results and elapsed cycles. Static min/max timing covers setup and hold. Maximum-delay simulation exercises one stimulus and does not replace fast-corner simulation.
