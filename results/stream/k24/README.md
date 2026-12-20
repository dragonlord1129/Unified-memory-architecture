# Kria K24 FIR implementation evidence

[Post-route results and IEEE ESL paragraph](results.md) · [Verified measurements](summary.csv)

Vivado 2025.2 synthesized and routed three ROM-specific builds for xck24-ubva530-2LV-c. Each executes four independent 128-output, four-tap FIR jobs, one launch per job, with status polling and no concurrent checksum. Global UMA uses a 16 KiB shared SRAM. The two split builds use the same 8 KiB host and 8 KiB device memory, copy engine and GPU. Serial and overlapping DMA differ in CPU firmware scheduling. Vivado specializes the netlists to the ROM contents, so schedule-specific changes in utilization or timing cannot be attributed solely to the controller.

## Static timing

| Schedule | Synthesized LUT / FF | Routed LUT / FF | BRAM tiles | 100 MHz setup (ns) | 25 MHz setup / hold (ns) |
|---|---:|---:|---:|---:|---:|
| Global UMA | 29,129 / 11,531 | 29,242 / 11,570 | 8 | −11.559 | +18.441 / +0.013 |
| Serial DMA | 31,401 / 12,310 | 31,536 / 12,326 | 2 | −11.116 | +18.884 / +0.013 |
| Overlapping DMA | 31,400 / 12,310 | 31,536 / 12,336 | 2 | −12.071 | +17.929 / +0.015 |

[Machine-readable synthesis, placement and timing results](static.csv)

All three routes had zero routing errors and used zero DSP blocks. Each missed its original 10 ns clock constraint. Reanalyzing the same routes with a 40 ns clock gave positive setup, hold and pulse-width slack in each design. The minimum pulse-width slack was +19.238 ns at 25 MHz. This is a common feasible internal clock. No maximum frequency, external I/O closure, board power or live K24 performance was established.

All three worst setup paths pass through the GPU lane combinational divider hierarchy and terminate at register-file data inputs. The FIR loop itself issues multiply and add instructions. Review the synthesized opcode selection and whether the divider is reachable before changing it. A follow-up experiment could compare an ISA-equivalent pruned ALU or a pipelined divider under matched constraints. Do not reuse the timing of the smaller addition-only ROMs as FIR timing.

## FIR demonstration

Keep the existing SIMT FIR kernel and CPU firmware for the memory comparison. For a live demonstration, add a thin AXI4-Lite wrapper for run control, latched cycle counters, readback and status. A PYNQ overlay on a compatible image can expose these registers to a notebook. Show the four job intervals on a common axis alongside measured output and reference samples. Keep Python and display latency outside the hardware interval. Capture readback before showing a pass. If demonstrating a continuous FIR, retain the last three input samples across adjacent blocks. The benchmark instead treats jobs independently.

A dedicated streaming FIR with four pipelined multiply-accumulates is a separate throughput experiment. Match the current coefficient order, 16-bit arithmetic and output truncation for a fair comparison. If using a conventional convolution IP, reverse the four coefficients to reproduce the program's forward sliding dot product. Measure AXI transfer overhead separately.

## Reproduction

This is the historical full-lane build. The current `make stream-k24` target measures the [optimized datapath](../k24_100/README.md) at 100 MHz. The target exports and tests demo firmware, then builds and simulates each design in sequence. Use STREAM_THREADS=1 and SIM_THREADS=off for minimum worker counts. The reported runs used one Vivado worker for UMA and two for the DMA builds. The UMA 25 MHz check reopened the same routed checkpoint in the GUI. The DMA builds changed clocks in memory after export. Neither method moves cells or reroutes nets.

The full checkpoints, utilization reports, timing paths, SDF, GUI logs and waveform files are local build products under `build/stream/k24/{uma,serial,overlap}`. The reported routes use the original clock target for placement. The simulator runs with a 20 ns half-period, maximum SDF annotation, 1 ps precision and primitive timing checks enabled. The checker watches the CPU register writeback port, status and internal clock. The second pass parses VCD independently and compares x6 readback against all 512 reference words. Markers exclude initialization and final CPU validation. The 26/27-launch crossover experiment remains RTL-only.

An initial UMA run with transport interconnect and zero pulse rejection was stopped because GPU evaluation took roughly a minute per clock. The comparative flow uses XSim's default inertial pulse filtering for all three modes. This can suppress short transients. Treat it as a separate simulation condition from the [earlier transport-delay addition tests](../../ieee_esl_repro.md). AMD describes the extra switches for exact pulse propagation in [UG900](https://docs.amd.com/r/2026.1-English/ug900-vivado-logic-simulation/Running-Timing-Simulation-Using-Third-Party-Tools). Static min/max analysis remains essential. The maximum-delay simulation exercises one stimulus and does not replace a fast-corner hold simulation.
