# Phase, parity and memory-service experiments

[Methods and replay](../../../research/cal/v8/) · [Original crossover data](../v5/odd/near/) · [Original PYNQ capture](../v6/capture/) · [Phase experiments](../v5/)

## Measured KD240 crossover

[Executed notebook](Executed.ipynb) · [Physical measurements](capture/gaps.csv) · [Raw captures](capture/) · [Original firmware](../v6/capture/gaps.csv)

The three equalized-firmware images passed all 360 batches at 99.999 MHz on PYNQ 3.0.1. Each condition ran in 30 shuffled rounds. The notebook checked 115,200 words and 4,680 status and counter values. Times are marker-to-marker cycles, excluding host I/O. Gap is DMA minus precise sharing. Positive values favor sharing.

| Launches | Shared | DMA | Original measured gap | Equalized measured gap | Adjacent prediction after padding | Odd prediction after padding |
|---:|---:|---:|---:|---:|---:|---:|
| 67 | 70,207 | 70,243 | +36 | +36 | +36 | +36 |
| 68 | 71,255 | 71,231 | −25 | −24 | −24 | −24 |
| 69 | 72,303 | 72,219 | −84 | −84 | −84 | −84 |

The adjacent prediction error fell from +64, +66 and +66 cycles to zero at all three counts. At 68 launches the intervention added one DMA cycle and corrected the predicted winner. It did not change the measured winner. The 75-case study below is RTL only.

## RTL experiments

| RTL comparison | Decisions | Incorrect choices | Maximum individual timing error |
|---|---:|---:|---:|
| Original pipeline, three phases, CPU-period totals across two policies | 864 | 0 | 240 cycles |
| Serial CPU, adjacent totals | 816 | 116 | 177,720 cycles |
| Serial CPU, CPU-period totals | 816 | 1 | 150 cycles |
| Serial CPU, matched totals | 816 | 0 | 0 cycles |
| Periodic grant stalls, matched | 102 | 0 | 992 cycles |
| Bursty grant stalls, matched | 102 | 0 | 1,350 cycles |
| Seeded grant stalls, matched | 102 | 3 | 2,374 cycles |

The 336 serial runs in serial.csv are an independently rerun subset of the 2,016 processor.csv simulations. The processor comparison uses precise sharing versus DMA. The CPU change reverses 93 strict decisions. On the quadratic workload at 31 launches the shorter timing calibration predicts shared 42,309 versus split 42,312. The actual split time is 42,296.

## Terminal cost

[Instruction counts](address.csv) · [Original pairs](original.csv) · [Equalized pairs](padded.csv) · [Control calibration](calibration.csv) · [Control targets](targets.csv) · [Additional original runs at four launches](original4.csv)

All 75 selected targets exceed four launches. On the original firmware the two-run pairs (1,2), (2,3), (1,3) and (2,4) miss 6, 7, 0 and 0 choices respectively. Equalized return-address construction removes all gap errors for these pairs on this sample. This is an intervention on the same cases, not a frequency estimate. Only DMA code changes. At 80 words the host destination for the third job requires one extra instruction for the odd buffer. Padding the other case changes the 68-launch DMA prediction and measured RTL gap to −24 cycles. The earlier KD240 result of −25 cycles refers to unmodified firmware.

## Single-target cost

[Seven randomized rounds](target.csv) at 31 launches compare direct evaluation (96 runs), the three totals at 2, 7 and 8 (288 runs), and all seven totals (672 runs). All predicted times are checked against the original triple schedule. The timings are host-specific.

## Implementation and rerun kit

[Notebook](KD240_Control_v8.ipynb) · [Board kit](https://github.com/dragonlord1129/Unified-memory-architecture/releases/download/uma-cal-v8/KD240_Control_v8.zip) · [Vivado summary](implementation.csv) · [Routed reports](routed/)

Vivado 2025.2 implemented the three equalized-firmware images at 100 MHz. All 12 shared/split AXI cases passed simulation. The kit contains a fresh notebook. The executed copy above preserves the actual board outputs. The [earlier executed notebook](../v6/KD240_Crossover.ipynb) uses the original DMA firmware.

| Launch counts | Setup slack (ns) | Hold slack (ns) | LUTs | Registers | Occupied CLBs |
|---|---:|---:|---:|---:|---:|
| 1, 2 | 0.881 | 0.010 | 53,909 | 39,931 | 99.07% |
| 3, 67 | 0.532 | 0.010 | 53,307 | 39,919 | 98.36% |
| 68, 69 | 0.783 | 0.010 | 53,434 | 39,928 | 98.92% |

Each image uses 11 BRAM tiles and 32 DSPs. Each passed timing, route and handoff checks, with zero unconstrained internal endpoints. Each DRC report lists 128 DSP pipelining advisories and one RTSTAT-10 warning for nets with no routable loads. Placement is dense. Recheck timing on any rebuild.

The manuscript uses the run after Vivado exited. Median seconds were 1.434 for three totals, 3.111 for seven and 1.708 directly. The first [concurrent run](target_concurrent.csv), which overlapped other build activity, is preserved separately (1.877, 4.117, 2.271 seconds). These are separate seven-round campaigns, not pooled observations.
