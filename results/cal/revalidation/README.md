# Refactored RTL on KD240

This directory contains fresh routed reports and PYNQ captures for the version with the CPU bus exposed to the board wrapper. The [original archive](../) remains separate. The [optical driver comparison](optical.md) uses the pinned optical overlay and a different protocol.

## Cost of measuring launch intervals

| Dual image at 100 MHz | LUT | FF | BRAM tiles | DSP | Setup slack (ns) | Hold slack (ns) |
|---|---:|---:|---:|---:|---:|---:|
| [Intervals disabled](reports/mix_switch_off/) | 44,520 | 25,578 | 11 | 32 | +1.074 | +0.010 |
| [Intervals enabled](reports/mix_switch/) | 44,643 | 25,724 | 11 | 32 | +1.230 | +0.011 |
| Enabled minus disabled | +123 | +146 | 0 | 0 | +0.156 | +0.001 |

The pair used identical CPU and GPU programs, target, timing constraints, Vivado flow and AXI interface. The only synthesized source difference was the CAL_NO_INTERVAL definition. It disables the previous timestamp, per-job index and period accumulator in both subsystems. Their readback slot returns zero. Launch counts, contention counters, completion checks and the marker timer remain active. The cost is **0.28% more LUTs and 0.57% more FFs** relative to the disabled full image. This measures one routed pair, not all instrumentation or a general frequency change.

The KD240 ran 30 repetitions for each of two architectures and two firmware banks per image. The [enabled](capture/mix_switch.jsonl) and [disabled](capture/mix_switch_off.jsonl) captures matched on all 512 output words per batch, marker cycles and every other statistic. At 11 launches shared SRAM took 21,067 cycles and overlapping DMA took 21,140. At 12 launches the corresponding values were 22,983 and 22,592. The winner switched in both builds.

## Reproduction

Run from the project root with Vivado 2025.2 and KD240 board support. The [AXI simulations](axi.txt) check both firmware banks on each subsystem.

    export CAL_BUILD_ROOT="$PWD/build/revalidation"
    bash research/cal/kd240/preflight.sh mix_switch mix_switch_off
    bash research/cal/kd240/build.sh mix_switch
    bash research/cal/kd240/build.sh mix_switch --no-interval
    python3 research/cal/kd240/revalidate.py collect "$CAL_BUILD_ROOT" mix_switch mix_switch_off

Collection checks the routed design, handoff, bitstream and rebuilt inputs and writes reports under results/cal/revalidation. Use a clean copy for a new campaign. Copy each generated uma.bit, uma.hwh and expected.json with the current research/cal/kd240/verify.py to its own board folder. Stop other FPGA clients. Run python3 verify.py in the PYNQ environment. This programs the board, sets PL0 for the KD240 and verifies 120 batches. Retain each JSONL under capture with the image name and no timestamp. To audit the archived pair locally, run

    python3 research/cal/kd240/revalidate.py check mix_switch mix_switch_off
