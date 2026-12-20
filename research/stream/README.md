# When does a separate device memory win?

Four FIR jobs of 128 samples each take **5,143 cycles with serial copies, 3,603 with overlap and 2,839 with Global UMA**. Overlap removes 29.9% of serial execution time. Of 1,052 DMA words, 751 access the device port while the GPU is busy. With an additional CPU checksum of six 16-word blocks per launch, the split device wins by 29 cycles at 27 launches per job. At 26 launches UMA wins by 39. These are deterministic RTL cycle counts at equal clock rates.

![Measured transfer timeline and crossover](../../results/stream/crossover.png)

[Vector figure](../../results/stream/crossover.pdf) · [Runs](../../results/stream/runs.csv) · [Engine transitions](../../results/stream/edges.csv) · [Model coefficients](../../results/stream/crossovers.csv) · [Boundary measurements](../../results/stream/boundary.csv)

## Protocol and ownership

Run `make stream-study stream-demo` from the repository root with Bash, Python 3, matplotlib, Verilator, GNU Make and a C++ compiler. The build uses temporary directories without spaces. The original single-buffer experiments keep their default launch encoding. This study sets BASED_LAUNCH=1 in all modes. Write 1 plus the 16-word-aligned base in words to START at 0x4000. The offset is latched only on an accepted idle launch. DMA descriptors use byte addresses. GPU addresses remain relative to the job. The GPU and SRAM ports keep their original response timing and round-robin contention.

Each job has distinct ramp inputs. The host initializes all jobs before marker 1. A job repeats the same stateless kernel R times with unchanged inputs. Only the final output is required on the host. Each batch ends at marker 2 after GPU completion and the last required download. The total column includes initialization and CPU readback up to marker 3. Both clocks start after reset. Compare these modes within this study, since the older benchmarks use different firmware.

* Global UMA processes each job in place in 16 KiB. Serial and overlap use the same 8 KiB host and 8 KiB device memories, a single bidirectional word DMA and two alternating device slots. The host working set ends before the scratch area at word 1920. A device slot occupies the combined input and output size rounded up to 16 words. Two slots must fit.
* Serial uploads, launches R times and downloads each job before proceeding. Overlap first uploads job 0. During the first launch of job j it drains j−1, then prefetches j+1 into that freed slot. It polls each DMA to completion via MMIO. It runs the CPU checksum, if enabled, then waits for GPU completion and finishes any resident launches. The last output drains after the batch. A single job has no overlap opportunity.
* CPU SRAM is reserved during DMA. The first checksum therefore follows any scheduled DMA. Remaining launches run the same checksum on both architectures. Each block sums the same 16 independent scratch words, 1 through 16, and firmware checks the sum against 136 times the block count. This is controlled CPU traffic. It does not model an application with independent CPU progress during DMA.
* The checker validates every GPU output once per launch against a Python oracle, all final CPU reads, directional copy volumes, launch counts and disjoint slots. Simultaneous counts busy cycles. Device words during GPU counts accepted device reads or writes, excluding stalled requests. In edges.csv, state bits 0, 1 and 2 represent GPU, upload and download activity. The demo target also checks that a corrupted final job fails.

## Predicting the first split-memory win

Let Δ(J,R) be overlapping DMA cycles minus UMA cycles for J independent jobs and R launches per job. Positive means UMA wins. Model the initial scheduling cost B(J) and the resident saving S separately.

    B(J) = Δ(J,1)
    S = Δ(1,1) − Δ(1,2)
    predicted Δ(J,R) = B(J) − J (R−1) S

If B is negative, DMA already wins at one launch. Otherwise, when S is positive, the first strict win is floor(B / (J S)) + 2. Equality is a tie. When S is zero or negative and B is nonnegative, the model predicts no switch. This follows from paying upload, drain and overlap contention once per job. Each extra launch can recover a fixed number of cycles from isolated CPU and GPU memory ports. S includes polling and loop effects. It can be negative.

For FIR-128 with six checksum blocks, Δ = 1,739 − 68(R−1). For status polling alone, Δ = 764 for this four-job batch. More reuse alone does not imply a reversal.

| Workload | Jobs | CPU reads per launch | Initial gap | Cycles recovered per extra batch repeat | First strict DMA win |
|---|---:|---:|---:|---:|---:|
| Add 64 | 4 | 16 | 1,667 | 16 | 106 |
| FIR 64 | 4 | 48 | 983 | 36 | 29 |
| FIR 128 | 4 | 96 | 1,739 | 68 | 27 |
| Cross-correlation 64 | 4 | 96 | 1,139 | 100 | 13 |
| Matrix 16 × 16 | 2 | 512 | 1,537 | 70 | 23 |

## Validation and scope

The [reuse sweep](../../results/stream/predictions.csv) uses the measured one-launch batch and single-job runs at R=1,2,3. For each architecture the first additional launch costs T(1,2)−T(1,1) and subsequent ones cost T(1,3)−T(1,2). This separates loop entry from steady execution. All 180 multi-job times at R=2,4,8,16,32,64 matched exactly. This is a consistency check on deterministic firmware with fixed loop bodies. The initial sweep informed the model. Twenty additional simulations checked the two adjacent reuse counts around all five predicted switches. No status-only case switched in the sweep.

The stronger test [uses four different sizes](../../results/stream/transfer.csv) and withholds all five-job measurements. Estimate B(5) = B(2) + 3[B(3)−B(2)] from fill, interior and drain behavior. Recalibrate S for each new kernel, size and CPU load. The [82 runs](../../results/stream/transfer_runs.csv) include 32 calibration runs and 25 pairs at five jobs. All 25 winner decisions matched, with 5.6 cycles mean absolute gap error and 12 cycles maximum. FIR-96, FIR-160 and cross-correlation-96 switched at 28, 19 and 7. Add-128 did not switch over the tested range. These points include targeted near-boundary probes. They are not independent random samples.

The model requires short RTL calibrations for the target workload. It does not predict arbitrary unseen kernels from byte counts. Changes to DMA bandwidth, port ownership, polling, clock ratio, bank policy, input updates or intermediate visibility require new calibration. Near ties can change with a few instructions. In particular, the matrix win at 23 launches is just three cycles. Report execution and full-run results separately. No board power, post-route clock advantage or hardware validation is claimed for this extension.

## FPGA demonstration

[Optimized K24 FIR implementation](../../results/stream/k24_100/README.md) covers the four-job stream at 100 MHz. The [earlier 25 MHz builds](../../results/stream/k24/README.md) retained the full lane datapath.

Run `make stream-demo` to export and verify CPU, GPU and reference images in `build/stream/demo/{uma,serial,overlap}-{1,26,27}`. The one-launch images are status-only. The 26 and 27 images use the same 96-read checksum. Select BASED_LAUNCH=1, BANK_MODE=0 and set both SPLIT and DMA to zero for UMA or one for serial and overlap. The optional final argument `based_launch` to research/route.tcl enables the offset for the five-argument image flow. Use mode dma for both copy schedules. Example from a fresh build directory with ROOT set to the absolute checkout path and Vivado on PATH:

```bash
vivado -mode batch -source "$ROOT/research/route.tcl" -tclargs xck24-ubva530-2LV-c 100 uma_soc dma "$ROOT/build/stream/demo/overlap-1" based_launch
```

For a live demonstration, probe accepted marker writes, busy, DMA running and direction, device handshakes and fault in an ILA. Trigger at marker 1 and capture the one-launch timeline with at least 8,192 samples. For longer runs use latched counters or event timestamps to avoid truncating the trace. Send counters to a host display through a board wrapper or JTAG. Show each run on a common cycle axis with GPU and copy lanes, readback status, and the signed gap. Display the two adjacent reuse cases side by side. Compare captured traces from separate builds at the same verified frequency. The supplied ROMs end in a stop loop. Raw activity pulses are too short for human-visible LEDs. Latch completion and verification status if adding LEDs. The host or an added checker must compare captured readback to gold.hex before indicating success.

The supplied plotting script renders simulated transitions. The matched FIR builds have been routed. The optional board wrapper, pins, ILA and display transport remain future work. Repeat timing analysis and verify on-device readback after adding debug or host interfaces.
