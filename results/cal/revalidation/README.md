# Refactored RTL on KD240

This directory contains fresh routed reports and PYNQ captures for the version with the CPU bus exposed to the board wrapper. The [original archive](../) remains separate. The [optical driver comparison](optical.md) uses the pinned optical overlay and a different protocol.

## Reimplementation and board coverage

All [12 routed images](implementation.csv) passed timing at 100 MHz on the K24 in Vivado 2025.2. The eleven standard images plus the counter-disabled control have zero failing timing endpoints, zero unconstrained internal endpoints and zero routing errors. The smallest setup slack is +0.582 ns and the smallest hold slack is +0.004 ns. The latter is a narrow margin. Each image uses 11 BRAM tiles and 32 DSPs. Each has 129 DRC warnings, comprising 128 DSP pipeline advisories and one RTSTAT-10 on unloaded SmartConnect nets. No DRC errors or critical warnings were reported.

[Physical captures](capture/) cover ten images including the control, 1,200 batches and 614,400 output words. All checks passed on PYNQ 3.0.1 at 99.999 MHz. The Ethernet link went down before mat_phase_b and mat_phase_c. Both have routed reports and AXI simulations only for this revision. The earlier captures are excluded from this count. The new data reproduce all three adjacent crossovers and all eight selected mixed and FIR cycle predictions. The two longer matrix predictions require the missing phase calibration. These targets were selected in the original study. The [prospective comparison](../blind/) uses separate RTL runs.

| Marker cycles, overlapping DMA minus shared | Lower reuse | Higher reuse |
|---|---:|---:|
| Mixed, precise | R=11, +73 | R=12, −391 |
| Matrix, global | R=19, +41 | R=20, −67 |
| Paced matrix, precise | R=22, +10 | R=23, −428 |

A positive difference means sharing was faster. These are firmware cycles. The Python and ARM frame measurements use different timing boundaries.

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

## Complete build and audit

Run the [eleven-image build loop](../../../research/cal/kd240/) with CAL_BUILD_ROOT exported as above, plus the counter-disabled build. The paired images and mix_cal use the original thread limits. The remaining images still use one synthesis worker and allow up to eight implementation workers. Build collection compares the generated sources and firmware to the actual staged inputs. Recreate a local bundle with the standard eleven-image notebook and the extra counter control in its own folder.

    python3 research/cal/kd240/revalidate.py collect "$CAL_BUILD_ROOT"
    python3 research/cal/kd240/revalidate.py builds
    python3 research/cal/kd240/package_recheck.py "$CAL_BUILD_ROOT" build/new-board-bundle

Audit the currently archived reports and physical captures without hardware using the first command below. The second command requires all twelve captures and additionally checks all cross-image predictions.

    python3 research/cal/kd240/revalidate.py archive
    python3 research/cal/kd240/revalidate.py audit
