# K24 unified memory experiments

Run from the checkout root on Linux with Python 3, pandas, NumPy, Matplotlib, Graphviz, Icarus, Verilator, a C++ compiler, Yosys and Vivado 2025.2 with K24 device support. Replace the installation placeholder before running. XSim must be able to start its simulation kernel.

```bash
export XSIM_BIN="<path-to-vivado>/bin"
export PATH="$XSIM_BIN:$PATH"
make verify UVM_SEED=1729
make research-memory-test research-controller-traffic research-dma-formal
make esl-bench
make research-residency research-arithmetic research-check
python3 research/bench.py --build build/repro --results build/repro/cycles.csv
python3 research/activity/run.py --cycles build/repro/cycles.csv --output build/repro/activity
for group in baseline smoke polling dma ablation alignment contention reuse full; do
  python3 research/bank_study/run.py "$group" --output "build/repro/$group.csv"
done
make research-plots
python3 research/publication/plot.py
for ext in svg png pdf; do
  dot -T"$ext" research/bank_study/architecture.dot -o "research/bank_study/figures/architecture.$ext"
done
```

The UVM driver runs add, dot and mul with demo and seed-generated inputs, then injects a wrong kernel. The expected negative control must fail with the RESULT identifier. The bank tests exercise both arbitration policies at five depths and three seeds. The RTL cache under `build/bank_study` keys binaries by Verilator version and source contents and cases by firmware, oracle, binary and arguments.

## Optimized FIR implementation at 100 MHz

[Verified results and IEEE ESL paragraph](stream/k24_100/results.md) · [Measurements](stream/k24_100/summary.csv)

At 100 MHz, maximum-delay post-route simulation verified all 1,536 FIR outputs with zero reported timing violations. Global UMA took 28.39 µs, serial DMA 51.43 µs and overlapping DMA 36.03 µs. These intervals exclude initialization and final validation.

[Datapath change and reproduction](stream/k24_100/README.md) · [Synthesis and timing](stream/k24_100/static.csv)

All three optimized FIR schedules met the 10 ns clock. Run `make lane-isa lint test stream-study stream-k24` in a desktop session with Vivado on PATH. The 100 MHz data use the decoder-specific GPU lane with 16 DSPs. The earlier builds below used no DSPs.

## Archived FIR implementation at 25 MHz

[Post-route simulation and proposed paper text](stream/k24/results.md) · [Combined metrics](stream/k24/summary.csv)

All 1,536 FIR readbacks passed with no reported timing violations at 25 MHz using default XSim pulse filtering. The matched UMA, serial DMA and overlapping DMA execution intervals were 2,839, 5,143 and 3,603 cycles.

[Full three-way K24 evidence](stream/k24/README.md) · [Static timing and area](stream/k24/static.csv)

The FIR stream is a separate matched comparison of four independent jobs with 128 outputs each, status polling and one launch per job. All three original FIR routes missed 100 MHz. At 25 MHz the worst setup margin across designs is +17.929 ns and the worst hold margin is +0.013 ns. The single-job 100 MHz addition measurements below use different firmware and give no FIR clock guarantee.

## Measured RTL results

[Full suite](benchmarks/full.csv) contains 1,083 checked cases. [Sweep](benchmarks/cycles.csv) contains 66 checked runs. [Paired results](benchmarks/comparison.csv) gives all 22 comparisons. The sets overlap. The original 84 legacy records and the 1,083 archived counter records match the new full run when excluding run IDs and binary names. Separate checks cover 216 controller traces, 360 residency cases, 192 arithmetic words and a 12-step DMA SAT proof.

The harness counts rising edges from the first edge out of reset through the third firmware marker. Execution is marker 2 minus marker 1. End-to-end is pre_marker + cycles + post_marker, including initialization, transfers, polling and verified host readback. Reset, offline ROM generation and simulation wall time are excluded. Each pair below is execution / end-to-end cycles. Speedup is serialized DMA divided by Global.

| Workload | Global | Precise | Split+DMA | Speedup |
|---|---:|---:|---:|---:|
| Matrix 16×16 ×1 | 4267 / 16578 | 4267 / 16578 | 5869 / 18180 | 1.375× |
| Matrix 16×16 ×32 | 136611 / 148922 | 136611 / 148922 | 138213 / 150524 | 1.012× |
| FIR 512 | 2783 / 20818 | 2783 / 20818 | 4911 / 22946 | 1.765× |
| FIR 512, four mixed operations/poll | 2854 / 20895 | 2956 / 20997 | 4910 / 22951 | 1.720× |
| 3×3 cross-correlation 512 | 5842 / 25203 | 5842 / 25203 | 8173 / 27534 | 1.399× |
| Stride-2 512 | 1054 / 30258 | 1054 / 30258 | 6233 / 35437 | 5.914× |

At matrix reuse 8 the execution advantage first falls below 5% among tested points. It stays positive through 32. FIR narrows from 2.045× at 32 outputs to 1.765× at 512. No extrapolated crossover is claimed. Mixed FIR takes 102 more cycles with Precise. Status-only polling gives a tie.

### Ideal double buffering

For each job H and D are measured inbound and outbound DMA busy cycles and G is measured GPU busy time. One bidirectional engine and one GPU give a steady-state interval floor of max(H+D,G). For N independent jobs the time floor is max(N(H+D), H+NG+D, H+G+D). Compare with N times measured serial cycles. For one matrix job H/G/D are 1026/4248/514. Sixteen jobs require at least 69,508 cycles versus 93,904 serialized. This optimistic bound assumes unchanged stage durations, independent buffers and no scheduling or port penalty. Some jobs exceed the existing 2,048-word device capacity when doubled. Current RTL serializes copies. The bound is not a hardware measurement or an achievable schedule guarantee.

## Implementation and maximum-delay checks

```bash
make esl-timing MODES="precise uma dma split_sram_bram"
make esl-gate MODES="precise uma dma split_sram_bram"
make esl-sweep HIGH=160 LOW=155
# Optional remaining architectures and the separate default firmware flow
make esl-timing MODES="scalar split conservative"
make fpga PART=xck24-ubva530-2LV-c CLOCK_MHZ=100
```

The target uses xck24-ubva530-2LV-c, 10 ns, 50% duty cycle and the status-polling 16-word addition. Each mode writes timing.rpt, pulse_width.rpt, area.rpt, power.rpt, clock.xdc, routed.dcp and clock_sweep.csv under `results/timing/<mode>`. Power is vectorless. Internal clock checks do not establish board I/O closure. The optional sweep reuses the Precise checkpoint, rounds half-periods up to whole ps, checks WNS/WHS/WPWS, and tests descending frequencies with max SDF until the first clean readback. See `results/timing/precise/sweep/sweep.csv`. Its result applies only to the sampled grid, route and stimulus. The older clock_sweep.csv checks only setup and hold.

| Archived K24 mode | LUTs | BRAM tiles | LUT as memory | WNS ns | WHS ns |
|---|---:|---:|---:|---:|---:|
| Global | 10167 | 8 | 40 | 3.650 | 0.010 |
| DMA | 11723 | 2 | 1064 | 2.340 | 0.009 |
| Precise | 10653 | 8 | 40 | 2.794 | 0.003 |

Source [archived FPGA table](../research/bank_study/results/fpga.csv). Vivado Synth 8-6904 mapped all sixteen 128×32 device arrays to LUTRAM for efficiency. Global uses 256×32 banks. The 1,556 LUT difference includes control logic. The block variant forces both underlying arrays to block storage. Equal logical capacity and different bank depths can consume different tile counts.

The [archived simulation](../research/bank_study/results/physical/precise/sdf_simulation.log) reports 75 FDRE width violations on control_data_reg[0].R despite +4.238 ns WPWS. The first pulse lasts 49 ps against 275 ps. The routed LUT driving synchronous R combines the response enable and address decode. The clock itself is not the violating pin. EXTRACT_RESET=no requests data-path implementation without changing response latency. No timing checks are disabled. The gate target requires successful backannotation, zero timing violations, busy/done/fault checks, the RTL marker interval (60 cycles for UMA or 219 for DMA) and 16 correct results. Internal probe names are route dependent.

### 100 MHz verification history

1. With the MMIO reset fix alone, Precise reached +2.976/+0.011/+4.238 ns (WNS/WHS/WPWS). The original pulse thresholds gave zero width warnings, but no completion at 100 or 50 MHz. A second 100 MHz test with both pulse error limits zero also failed readback. The default flow retains the original pulse thresholds.
2. The first load showed X bits in the selected lane 1 and 5 addresses at 6.749 µs. The corresponding block membership bits became X, then the scheduler entered 1x0 at 6.788878 µs. For aligned R15-relative loads and stores the low four bits are the lane ID and the remaining bits are the displacement. Concatenating them avoids the general ALU address path for this case. This change restored all 16 readbacks and the 60-cycle interval. The intermediate route still had 51 width failures each on issued and wb_retired with 83 ps low pulses on synchronous R.
3. The final Precise netlist ties R low on those two registers and the MMIO status register. The advance and decode logic now feed their data inputs. The setup/hold-only sweep brackets 158–159 MHz. The separate max-SDF test uses the exact simulated period below. It establishes a passing sample for the routed addition stimulus only.

| Final run | Status |
|---|---|
| Precise 100 MHz static | PASS, WNS +3.691 ns, WHS +0.011 ns, WPWS +4.238 ns, 10,383 LUTs, 8 tiles, 0.226 W vectorless |
| [Precise 100 MHz max SDF](verification/precise_100mhz.txt) | PASS, zero timing violations, 16 words, 60 cycles |
| [Precise upper-frequency check](verification/sweep.csv) | PASS at 157.978 MHz (6330 ps), +0.021/+0.011/+2.403 ns, 16 words and zero timing violations. 158.983 MHz fails setup at −0.019 ns |
| [Global UMA max SDF](verification/uma_100mhz.txt) | PASS, zero timing violations, 16/16 words, 60 cycles |
| [Split+DMA automatic max SDF](verification/dma_100mhz.txt) | PASS, zero timing violations, 16/16 words, 219 cycles |
| [Split+DMA forced BRAM max SDF](verification/split_sram_bram_100mhz.txt) | PASS, zero timing violations, 16/16 words, 219 cycles |
| Other modes and separate default firmware flow | PENDING_LOCAL_RUN |

### Split+DMA pulse-width diagnosis

The first automatic route produced two 137 ps pulses. The first forced-BRAM route produced four warnings for 113 ps and 84 ps pulses. Both routes returned the correct 16 values in 219 cycles, but failed the 275 ps minimum high width on FDRE.R for req_type[2] and req_dst[0] in the GPU memory scheduler. These data fields have no RTL reset. Vivado had extracted a shared combinational decode onto their synchronous reset inputs.

For both DMA architectures, research/route.tcl enables K24_DMA_REQUEST_DATA. The EXTRACT_RESET=no attributes in rtl/gpu/memory_scheduler.sv keep the decode on the data path. The BRAM choice remains independent. This adds no architectural cycle and leaves the UMA builds unchanged. The pulse rejection limits remain at zero and error limits at 100 percent. No primitive checks are disabled.

The automatic LUTRAM route then showed a 17 ps pulse on bank 4 read_data[1]. The second result was unknown. Keeping invalid-address zeroing off the output register reset pin eliminated that warning. It increased the automatic build from 11,846 to 12,379 LUTs before changing placement.

The default and Explore placements then returned unknown bits in word 7 despite zero timing warnings. Lane 7 read the expected 3 and 2, but its adder output and GPU write data contained unknown upper bits before DMA copied the result. The automatic DMA build now uses Vivado `place_design -directive AltSpreadLogic_high`. This placement passed with 12,391 LUTs. The precise cause of the earlier simulation unknowns remains unresolved. The passing result applies to the identified checkpoint and workload. Recheck after changing placement, the tool version or the program.

Run `make esl-gate MODES="uma dma split_sram_bram"` to repeat just these checks using the existing checkpoints. Each mode uses a separate `build/bank_gate/esl-<mode>` directory. Inspect xelab.log for successful max SDF annotation, gate.log for timing and simulation messages, and gate_verdict.txt for the Python check of probes.vcd. The revised harness detects the x30 marker writes that coincide with marker stores in this firmware and checks x6 writebacks against the addition oracle. This avoids route-specific memory bus names. The table reports marker differences, independent of the absolute start edge.

### Matched final K24 routes

[Machine-readable measurements](verification/k24.csv) and [6330 ps readback](verification/precise_6330ps.txt). All rows use the same final RTL and logical memory capacity. Slacks are in ns and power is Vivado vectorless total on-chip power in watts.

| Mode | LUT | FF | Memory LUT | BRAM | WNS | WHS | WPWS | W |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Global | 10295 | 7295 | 40 | 8 | 3.355 | 0.013 | 4.238 | 0.224 |
| Precise | 10383 | 7322 | 40 | 8 | 3.691 | 0.011 | 4.238 | 0.226 |
| DMA auto | 12391 | 8080 | 1064 | 2 | 2.860 | 0.014 | 4.238 | 0.262 |
| DMA block | 10798 | 7564 | 40 | 10 | 3.626 | 0.012 | 4.238 | 0.229 |

Forcing BRAM saves 1,593 LUTs versus automatic DMA and costs eight additional tiles. It leaves a 503-LUT premium versus Global. The total difference includes the reset mapping and placement changes below, so it cannot be attributed solely to RAM primitives. The device side uses sixteen RAMB18s, and the host uses two RAMB36s. Raw reports, logs and DCPs are local build products under `results/timing`. Use the commands above to regenerate them. The reported results cover an internal-clock implementation and simulation, without a board test.

### Historical power and route reproduction

Run these separately to refresh the legacy build tree and archived tables. The scripts write into the study directory. Functional power simulation and max SDF have different acceptance criteria.

```bash
modes="scalar split dma uma conservative precise"
bash research/bank_study/physical.sh $modes
bash research/bank_study/power.sh $modes
python3 research/bank_study/physical_results.py
bash research/bank_study/job_gate_power.sh $modes
python3 research/bank_study/gate_results.py
bash research/bank_study/gate.sh
```

### Changes

- Moved MMIO and CPU bookkeeping reset inference onto the data path, simplified aligned lane-ID address formation, added routed reports, slack checks and SDF sweep.
- Added opt-in split_sram_bram synthesis and an analytical overlap bound. Default memory inference is unchanged.
- Exported both cycle windows, size and reuse series, and paired arbitration measurements.
- Renamed the unflipped filter to 3×3 cross-correlation (xcorr). The scalar code and GPU use weight j, and the oracle uses 3y+x. Historical CSV labels were migrated without recomputing historical IDs. Original input hashes describe the original checkout.
- Replaced machine paths in tracked text with placeholders, added the split line port and identified the integrated Booth multiply ALU. Divide is unexposed in the integrated ISA.
