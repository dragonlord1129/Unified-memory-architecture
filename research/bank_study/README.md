# When do bank-aware grants help? A controlled FPGA study of shared SRAM, DMA and host polling

## Executive summary

A five-stage RV32I-subset host and a four-warp accelerator can exchange a result through a common physical SRAM without first copying its inputs into accelerator memory. On the 16 × 16 matrix multiply, that saves 1,602 cycles against a real 32-bit DMA engine and 9,227 against CPU copying. All three shared controllers finish in 4,267 cycles when the host simply polls the status register. Under deliberately concurrent reads to host scratch bank 7, precise bank arbitration finishes in 4,441 cycles and global arbitration takes 5,301. Which comparison one chooses changes the engineering conclusion.

Across 208 matched global-versus-precise conditions, precise arbitration wins 84, ties 113 and loses 11. These are counts over the chosen experiment grid. They do not estimate the frequency of wins in applications. On the routed Kria K24 addition build, the precise design costs 486 additional LUTs and its highest passing integer clock on that placement falls from 157 to 138 MHz. At the common 100 MHz operating point it meets both setup and hold timing. The evidence supports conditional concurrency and a quantified implementation cost.

## Architecture and ownership

![RV32I, SIMT scheduler, control registers and shared physical banks](figures/architecture.svg)

The CPU fetches its own ROM, decodes register operands, executes, accesses memory and writes back. The memory stage holds the instruction through a stalled request and forwards the returned load value to dependent instructions. Firmware initializes the inputs. A CPU write of one to byte address 0x4000 launches an idle GPU and clears its previous done bit. A second launch while busy has no queue slot. Reading 0x4004 returns busy in bit 0 and done in bit 1 through the control path. Each GPU warp executes the program in its own instruction ROM context. The coalescer converts unserviced active lanes into one or more aligned 16-word transactions and scatters load results to the requesting lanes.

In shared mode, byte addresses 0x0000 through 0x3fff cover 16 KB. Each bank stores 256 words of 32 bits. The CPU bank is the word address modulo 16 and its row is the byte address divided by 64, rounded down. The GPU supplies aligned word addresses and its row is the word address divided by 16. In split mode the host has 8 KB below 0x2000. The upper 8 KB aperture addresses the accelerator store, which the GPU sees starting at word zero. Equal total capacity gives the two systems different maximum single-buffer sizes. All matched workloads fit both.

Software owns input initialization, launch, completion and output visibility. Normal host traffic uses a private scratch region. The CPU may consume the output after observing completion, and split firmware first copies required output back. There are no data caches, address translation, page migration or hardware cache-coherence protocol. A same-address simultaneous access follows the winning transaction order. An unaligned or out-of-range shared request sets a sticky fault until reset. Reset controls requests and responses while retaining bank contents.

### Global, conservative and precise grants

The global controller chooses one whole request even if the other client could use an idle bank. The conservative controller can share a cycle with a masked GPU store. It reserves every bank on a load. The precise controller derives a separate **read** mask from active, unserviced lanes belonging to the currently selected line. Each selected word offset sets one bit. Multiple lanes reading one word require a single bank read. The registered mask remains paired with that line during a stall. Store PACK produces its own enables and data. The scheduler retains the requesting lanes to distribute returned data.

```text
When reset is inactive and neither client has a response pending:
    If both requests are legal, bank awareness is enabled, and GPU demand
    excludes the CPU bank, accept both.
    Otherwise choose the only requester, or use round-robin priority if both request.
For each physical bank:
    Select the accepted GPU row and data if this transaction uses the bank.
    Otherwise select the accepted CPU row and data if it addresses this bank.
    Issue at most one synchronous operation.
Return a response independently to each accepted client on the next cycle.
After an exclusive grant, give the other requester priority on the next conflict.
```

| Example edge | Global arbitration | Precise arbitration |
|---|---|---|
| CPU reads bank 7, row 3. GPU reads banks 0 and 1, row 8 | One request accepted | Both accepted. Three banks perform one read each |
| Following cycle | One response, grant bubble | Two responses, grant bubble |
| CPU writes bank 0. GPU reads bank 0 | One accepted according to priority | Same rule, even if the rows differ |
| Next available edge with loser still requesting | Loser can proceed | Loser can proceed. An accepted earlier store is visible to the later load |

A cycle saved at the controller can change the phase of later CPU and GPU requests. Hence more paired grants can coincide with a longer application run.

### Split memory with DMA

| Byte address | CPU access | Value |
|---|---|---|
| 0x4010 | Write | Source byte address |
| 0x4014 | Write | Destination byte address |
| 0x4018 | Write | Number of 32-bit words |
| 0x401c | Write / read | Write 1 to start. Read bits 0, 1, 2 for busy, done, error |

The engine latches its configuration while idle, validates both aligned ranges in opposite apertures and streams words through a one-word buffer. A destination acceptance may coincide with the next source read on the other physical memory. Source data and destination acceptance use separate handshakes. The last destination response sets done. Aligned, legal zero-length descriptors complete immediately. Invalid descriptors set error without touching memory. Starts and register writes during an active transfer have no effect. Reset cancels remaining operations. Writes already accepted remain in SRAM. The split controller reserves its scalar ports during DMA, and firmware polls MMIO. The benchmark ROMs issue legal descriptors and poll for done. An application that accepts arbitrary descriptors also needs an error exit, since these benchmark loops would otherwise keep polling on error. The measured jobs perform input transfer, compute, and output transfer in order.

## Method and verification

The historical reference is commit `5105a1515343000a6b0c2afe7d60a3538d11480d`. All 84 original rows reproduced byte for byte. The 16 × 16 matrix was 85,863 scalar, 13,498 split-copy and 5,301 global UMA cycles. A fresh clean-poll comparison changes two of those numbers. The original firmware and checked input hashes are recoverable from the baseline commit and audit. [Original CSV](original/cycles.csv) · [Audit and environment](AUDIT.md)

The primary interval starts on the CPU's accepted write of marker 1 at 0x1ff0, after matched input initialization. It ends at marker 2 after the output becomes host-accessible. It includes descriptor setup, required copying, launch, polling, computation and required output transfer. Firmware reads the result words after marker 2 and writes marker 3. The testbench validates addresses and returned values against Python. The separate initialization and validation cycle counts permit a start-through-validation comparison. Kernel-only busy time covers a smaller interval. Padded vector tails can execute extra lane operations. Speedups and throughput use the logical work requested.

The full suite has 1,083 checked SoC runs. It covers addition, elementwise multiplication (historically called `dot`), matrix multiply, four-tap FIR, 3 × 3 cross-correlation, strided read-modify-write, and a genuine dot-product reduction. The reduction broadcasts operand pairs and accumulates a sum in a lane register since this ISA lacks a cross-lane shuffle. The oracle checks its one output. A separate 360-run vector residency experiment checks every GPU-produced version and every required host copy. Inputs in that experiment use seeds 17, 1729 and 8041. Test vectors stay within representable arithmetic ranges. A separate arithmetic test checks 192 boundary results across all six modes. Cases include zero, the high bit, 0xffff, 0x10000 and 0xfffffffe. SIMT loads truncate to the low 16 bits and stores zero-extend the modular arithmetic result. The scalar reference uses 32-bit modular arithmetic. Overflow cases with differing numerical contracts are excluded from matched performance comparisons. [Verified arithmetic words](results/arithmetic.csv)

The Icarus regressions exercise the CPU, coalescer, integration and both new controllers. The independent bank scoreboard compares each accepted operation with a word array, checks the response client and value, and scans the final memory. Thirty randomized runs cover two modes, five depths (4, 8, 16, 32, 64 KB) and three seeds. At 4,000 CPU/GPU pairs per run that gives **240,000 accepted randomized transactions** across both variants. Directed cases cover same and different rows, zero/single/full/alternating masks, all read/write combinations and sustained alternating conflict winners. The coalescer test holds requests under backpressure and includes two active lanes reading the same word. The DMA stream test checks addresses, returned data, counts, reset, retried starts, both directions, a 2,048-word transfer, invalid ranges and independent backpressure. UVM exercised three demo kernels with two input sets each and detected the deliberately incorrect image. [Controller log](results/controller-tests.log) · [Integration](results/regression.txt) · [UVM](results/uvm.txt)

The integrated DMA contention test holds a CPU load across an active transfer, checks all 16 copied words via the GPU line port and verifies a rejected crossing descriptor. Yosys SAT also checked the actual DMA RTL for 12 clock steps starting from reset, with arbitrary commands, data and independent port readiness. The harness assumes one response on the cycle following an accepted memory operation. The bounded checks cover status encodings, legal zero-length completion, invalid starts, aligned in-range addresses, stable denied payloads and direction stability. A bounded proof leaves longer histories and the full-system controller outside its scope. [Executable properties](../../tests/copy_dma_formal.sv) · [SAT verdict](results/dma-formal.txt)

## End-to-end performance

| Workload | Data footprint, bytes | Scalar | Split CPU copy | Split DMA | Global UMA | Conservative | Precise |
|---|---:|---:|---:|---:|---:|---:|---:|
| Matrix 16 × 16 | 3,072 | 85,863 | 13,494 | 5,869 | 4,267 | 4,267 | 4,267 |
| FIR, 512 outputs | 4,124 | 43,528 | 15,167 | 4,911 | 2,783 | 2,783 | 2,783 |
| Cross-correlation, 512 outputs | 4,532 | 98,952 | 19,450 | 8,173 | 5,842 | 5,842 | 5,842 |
| Stride-2, 512 updates | 6,144 | 8,712 | 31,785 | 6,233 | 1,054 | 1,054 | 1,054 |
| Dot reduction, 16 terms | 132 | 440 | 858 | 583 | 452 | 452 | 452 |
| Dot reduction, 64 terms | 516 | 1,752 | 3,256 | 2,018 | 1,698 | 1,698 | 1,698 |

![Matched end-to-end cycles at four working-set sizes](figures/matched.svg)

The DMA changes the relevant comparison substantially. Relative to DMA, UMA is 1.38× as fast on the matrix, 1.76× on FIR, 1.40× on cross-correlation and 5.91× on the strided update. The latter preserves untouched output words and transfers the entire initialized output region under the split protocol. A packing or scatter/gather DMA would be a different baseline. For matrix through stride respectively, the DMA transfers 768, 1,031, 1,133 and 2,560 words in 1,540, 2,066, 2,270 and 5,124 busy cycles. This is about 0.50 words or 2 bytes per active DMA cycle. Actual elapsed application time also includes CPU setup and completion detection.

Addition gives a particularly clear small-job crossover. Scalar takes 24 and 42 cycles for one and two elements, ties UMA at 60 cycles for three, and takes 78 against UMA's 60 at four. For the true reduction, scalar wins at 16 terms and UMA wins at 64. These two samples bracket a change in ordering. [Every matched workload and size](results/matched.csv) · [Speedups and throughput per LUT at 100 MHz](results/normalized.csv)

### Polling, contention and useful host work

| Matrix policy | Memory organization | Host cycles | GPU busy | GPU lost grants | Dual grants |
|---|---|---:|---:|---:|---:|
| Historical read of word zero and status | Global / conservative | 5,301 | 5,281 | 508 | 0 |
| Same historical instructions | Precise | 4,501 | 4,481 | 108 | 80 |
| Extra register instruction and status | Global / precise | 4,267 | 4,248 | 0 | 0 |
| Status only | All shared variants | 4,267 | 4,248 | 0 | 0 |
| One scratch-bank-7 read per poll | Global | 5,301 | 5,281 | 508 | 0 |
| Same bank-7 firmware | Precise | 4,441 | 4,423 | 87 | 86 |
| Independent checksum, then status | All shared variants | 4,266 | 4,248 | 0 | 0 |

In the historical loop the status load overwrites the register that just received the SRAM word. Replacing the redundant read with a register instruction preserves the instruction count and restores the clean matrix time. A load and an arithmetic instruction have different service latencies. The matched control and the 508 observed losses together explain why attributing the full 1,034-cycle improvement to bank arbitration would overstate its contribution. In the clean global matrix run the launch follows the first marker by nine cycles. GPU busy occupies 4,248 cycles and the CPU receives done three cycles after busy falls. The remaining interval includes control and marker instructions.

The fixed-bank experiments issue one, four or sixteen reads, writes or alternating operations between polls. An intensity of one in the alternating policy executes only the first read. Requested instruction count and achieved request rate are distinct. The useful host task sums 16 independent words, checks for 46 and makes an erroneous checksum fatal. Its matrix run finishes one cycle earlier than clean polling because completion is sampled at a different point. A passive monitor timestamps the successful checksum branch in execute. Measured from marker 1, the shared host finishes its checksum at cycle 76, the GPU finishes at 4,258, and the combined job ends at 4,266. The respective DMA timestamps are 1,132, 5,314 and 5,868. Input copying moves the launch later in the DMA run.

The strongest precise/global cycle speedup was 1.194× on the bank-7 matrix run. FIR with four mixed operations per poll illustrates the opposite outcome. Global takes 2,854 cycles and precise takes 2,956 despite 64 paired grants. CPU lost grants fall from 138 to 56 while GPU lost grants rise from zero to eight and GPU busy time increases by 101 cycles. The extra concurrency changes subsequent arbitration and instruction timing. This counterexample rules out reasoning about total runtime from the number of concurrent grants alone.

![Polling controls and measured request overlap](figures/polling-contention.svg)

![Transfer, contention, utilization and ablation](figures/transactions.svg)

### Reuse and host visibility

| 32 launches of 32-element addition | Split CPU copy | Split DMA | Each shared variant |
|---|---:|---:|---:|
| Inputs resident, only final output visible | 3,597 | 2,692 | 2,435 |
| Inputs resident, every output visible | 15,656 | 5,699 | 2,435 |
| One input changed each time, every output visible | 35,682 | 16,673 | 10,402 |
| Both inputs changed each time, every output visible | 55,708 | 27,647 | 18,369 |

The first two rows perform the same additions. Changing the visibility contract increases DMA time by 3,007 cycles, entirely at the application boundary. Shared SRAM already exposes each completed output in place. Updating inputs costs CPU instructions even on UMA, which explains why the last two UMA rows also grow. Required input and output word counts are checked against observed transfer counts. [360 version-checked measurements](results/residency.csv)

![Amortized cycles per vector with four visibility and input-update contracts](figures/residency.svg)

### Address layout and scaling

Shifting a matrix job by one word changes precise UMA from 4,501 to 5,333 cycles under bank-0 host reads. The shifted run has more dual grants (136 against 80) but adds line fragments. Across the nine isolated stride settings the logical job remains 32 updates. A stride of one fills every store word and finishes in 74 clean UMA cycles. Stride 32 enables one word in each 16-word store line and takes 291 cycles. The allocated region also grows with stride, so the split copy timings include more bytes. The scalar update loops have constant useful iteration count.

![Effect of offsets across a full 16-word line](figures/alignment.svg)

![Store utilization and scalar crossover](figures/stride-size.svg)

The controller depth experiment changes SRAM depth while retaining sixteen physical banks and 16-word GPU lines. A stable paired-request fraction across depths follows from the low bank bits selecting the port independently of the row. The 32 and 64 KB tests instantiate the controller directly. The integrated SoC has fixed MMIO at 0x4000. Firmware ROM capacity, four warp contexts, line offsets, lane masks and GPU address width also constrain system scaling. Reproducing the curve with 4 or 8 banks would require explicit multi-cycle service of a 16-word line.

![Controller capacity sweep, points show observed seed ranges](figures/capacity.svg)

### Execution model

For sequential split memory, the job consists of setup, inbound transfer, launch, GPU execution, completion detection and outbound transfer. A compact empirical model uses the measured clean UMA time for the compute/control term and adds an intercept and a charge per transferred word. Fitting only to 32- and 64-element adds gives 12 cycles/word plus 10 cycles for CPU copying and 1.96875 cycles/word plus 68 for DMA. For the four larger workloads the absolute error is below 0.014% and 1.14%, respectively. DMA setup varies with descriptor count and loop synchronization. This predicts the transfer penalty given compute time and volume. It cannot predict an unseen kernel's compute time by itself.

For repeated jobs the two-point model is T(R) = T(1) + (R−1)[T(2)−T(1)]. On R = 4, 8, 16 and 32 across all residency policies and seeds, mean absolute percentage error is 2.34% and maximum is 6.16%. R = 1 omits the repeat-loop instructions present at larger R. Each simulated cycle count is deterministic for the ROM and inputs. [Transfer predictions and residuals](results/transfer-model.csv) · [Reuse predictions](results/reuse-model.csv)

### Saturated controller traffic

The independent stream generator queues 256 GPU loads with one new line scheduled every two cycles. A CPU stream offers 32 to 256 reads at intervals of 16 to two cycles. The timestamp and payload of a given request are fixed before arbitration. A denied request stays at the head of its queue. Every returned word is checked against its absolute word index. Tests vary CPU bank (0, 15, sequential or pseudorandom) and GPU demand (1, 4 or 16 words starting at bank zero).

For 256 requests per client and one-word GPU loads, global and conservative arbitration take 1,023 cycles. If the CPU continually targets bank 15, precise arbitration takes 511 cycles, close to a twofold transaction-rate increase. If it targets bank zero, precise also takes 1,023 cycles. A sequential CPU bank stream takes 543 cycles with the precise controller. Across the 216 traces, the longest continuous denial of a valid CPU or GPU request is three cycles. These figures describe a continuously supplied memory interface. Application instruction streams rarely maintain that load. [Controller traces](results/controller-traffic.csv)

![Queued, equal-arrival read streams with a hostile or disjoint CPU address pattern](figures/traffic.svg)

## FPGA implementation

All six SoCs were synthesized, placed, physically optimized and routed with Vivado 2025.2 on xck24-ubva530-2LV-c. All use the 16-element addition workload, architecture-specific host firmware, common GPU firmware, clean polling and a 10 ns clock. Scalar excludes the accelerator. These are ROM-specialized builds. Resource counts for a different ROM, a system with externally writable instruction storage or a board wrapper can differ.

| Configuration | LUTs | LUTs used as RAM | FFs | BRAM tiles | DSP | Setup slack at 100 MHz, ns | Hold slack, ns | Fixed route pass / first fail, MHz |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Scalar | 460 | 40 | 387 | 4 | 0 | 4.498 | 0.021 | 181 / 182 |
| Split CPU copy | 11,268 | 1,064 | 7,825 | 2 | 0 | 2.777 | 0.011 | 138 / 139 |
| Split DMA | 11,723 | 1,064 | 8,093 | 2 | 0 | 2.340 | 0.009 | 130 / 131 |
| Global | 10,167 | 40 | 7,311 | 8 | 0 | 3.650 | 0.010 | 157 / 158 |
| Conservative | 10,366 | 40 | 7,308 | 8 | 0 | 3.862 | 0.011 | 162 / 163 |
| Precise | 10,653 | 40 | 7,326 | 8 | 0 | 2.794 | 0.003 | 138 / 139 |

The DMA adds 455 LUTs and 268 FFs relative to CPU copy. Precise adds 287 LUTs over the conservative design, with the same number of block RAM tiles. The shared SRAM design shifts storage from distributed RAM toward block RAM relative to split. Report resources individually because a LUT saved and a BRAM consumed have different values on different devices. The baseline and precise critical paths both run from warp selection to the GPU register file, on different endpoints. The conservative path runs from the memory scheduler's queue pointer to a registered address. The DMA build's critical path reaches the accelerator bank read-data register from the scheduler state. Integrated changes affect placement elsewhere, so the clock difference cannot be assigned entirely to the bank-mask gate.

The physical precise implementation uses sixteen RAMB18E2 primitives for eight 36 Kb-equivalent tiles. REQP-1840 is absent from all six archived K24 DRC reports. All six routes recorded zero nets with routing errors and zero total negative setup slack at 100 MHz. The frequency bracket comes from reapplying clock constraints to the same routed checkpoint and checking register-to-register setup and hold. It is a one-placement result. Unspecified I/O standards and pin locations (NSTD-1 and UCIO-1) remain on the top-level ports. A board-specific wrapper, pin constraints and external I/O timing are still needed for board sign-off. [Route, DRC, area, timing and ROMs by mode](results/physical) · [Endpoints and sweep brackets](results/fpga.csv)

![Routed logic, block RAM and frequency by configuration](figures/implementation.svg)

## Power and energy

Vivado estimated power on each routed K24 checkpoint at 100 MHz using the same typical process and 25 °C ambient. XSim executed each corresponding RTL ROM, checked all 16 CPU readbacks, and recorded SAIF from the first through the second job marker, including both transfer directions where required. The parser checks marker duration against the cycle count. The simulator's period is 10 ns. Total energy per job in nJ equals watts multiplied by duration in ns. Division by 16 gives energy per useful vector output.

| Mode | Window, ns | Activity matched | Vectorless total, mW | RTL-SAIF dynamic + static, mW | Estimated total, nJ/job | Dynamic, nJ/job | Total, nJ/output |
|---|---:|---:|---:|---:|---:|---:|---:|
| Scalar | 2,940 | 34.44% | 204 | 6 + 199 | 602.70 | 17.64 | 37.67 |
| Split CPU copy | 6,460 | 3.60% | 241 | 25 + 199 | 1,447.04 | 161.50 | 90.44 |
| Split DMA | 2,190 | 3.64% | 244 | 30 + 199 | 501.51 | 65.70 | 31.34 |
| Global | 600 | 3.58% | 224 | 25 + 199 | 134.40 | 15.00 | 8.40 |
| Conservative | 600 | 3.31% | 226 | 25 + 199 | 134.40 | 15.00 | 8.40 |
| Precise | 600 | 2.17% | 228 | 26 + 199 | 135.00 | 15.60 | 8.44 |

Only 471 of 21,739 design nets match the precise RTL activity trace. Synthesis changes names and structure, and the two representations have different internal signals. Vivado also warns about assumed activity on high-fanout reset nets. The reported 1 mW difference between precise and global falls below what this method can resolve with confidence. Static device power accounts for most estimated energy in these short jobs. The known cycle difference contributes directly to the energy calculation. The separate historical XC7 result used a different device, a functional-netlist trace and a GPU-busy window at 50 MHz. Physical board rail readings remain unavailable. [Matched nets, unmatched nets, static/dynamic energy and raw reports](results/fpga.csv) · [Historical XC7 measurement method](../README.md#power-from-the-routed-netlist)

![Estimated power and energy for one 16-element addition](figures/energy.svg)

### Switching activity from the routed functional netlists

Each of the six routed addition images also executed in XSim using FPGA primitives. The monitor checked the start marker against the expected cycle, counted the interval to output readiness and independently compared all 16 CPU writeback values with the addition oracle. The waveform supplied to Vivado includes the split input and output transfers. The routed functional trace omits path-delay glitches. These results provide the strongest matched energy estimates in this study.

| Configuration | Matched nets | Host-visible cycles | Dynamic mW | Total mW | Total nJ/job | Total nJ/output |
|---|---:|---:|---:|---:|---:|---:|
| Scalar | 87.2% | 294 | 6 | 205 | 602.70 | 37.669 |
| Split CPU copy | 63.1% | 646 | 22 | 221 | 1,427.66 | 89.229 |
| Split DMA | 63.6% | 219 | 26 | 225 | 492.75 | 30.797 |
| Global | 63.9% | 60 | 27 | 226 | 135.60 | 8.475 |
| Conservative | 64.5% | 60 | 27 | 226 | 135.60 | 8.475 |
| Precise | 63.5% | 60 | 28 | 227 | 136.20 | 8.512 |

On the precise design the matched-net fraction rises from 2.17% with RTL activity to 63.54% with the routed trace. Estimated dynamic power changes from 26 to 28 mW. Split DMA reduces energy per vector from 1,427.66 nJ with CPU copying to 492.75 nJ. Global shared SRAM gives 135.60 nJ. In this addition there is no host data contention, so precise arbitration supplies no cycle benefit and its estimate is 136.20 nJ. Incomplete activity matching, static device power, milliwatt rounding and Vivado's reset-activity warning limit interpretation of small differences. [Gate-level measurements](results/gate-power.csv) · [Validation transcripts and Vivado reports](results/physical)

![RTL and routed functional net activity coverage and dynamic power](figures/gate-power.svg)

### Maximum-delay timing simulation

**Update.** [The revised K24 Precise design](../../results/ieee_esl_repro.md) passed max SDF at 100 MHz and 157.978 MHz with 16 checked words and zero violations. The following failure and linked reports describe the archived route.

**The original precise K24 addition failed the 100 MHz maximum-delay simulation.** XSim annotated the routed SDF. The waveform reached the first job marker and busy asserted at 6.701 µs. By the 12 µs observation limit, done was still low, fault was low, and the CPU had returned zero of the required 16 outputs. XSim reported 75 minimum pulse-width violations on the R input of the mapped control-data bit-zero register. The first reported pulse was 49 ps against a 275 ps limit. This identifies a failing check. Its causal relationship to the GPU staying busy remains unresolved. Passing static setup/hold and the functional netlist cannot establish timing-simulation or board operation. To investigate, trace the GPU reset release, first warp issue, memory handshakes and halt path against the functional trace, then check the generated control pulse at the mapped primitive. The failed trace is excluded from the energy estimates. [Simulator transcript](results/physical/precise/sdf_simulation.log) · [Routed signal trace](https://github.com/dragonlord1129/Unified-memory-architecture/blob/34a24d043ceac3ce1fc6689ed8da334b565cf53c/research/bank_study/results/physical/precise/sdf_probes.vcd)

## Counter definitions and reproducibility

| Record fields | Definition |
|---|---|
| cycles, busy_cycles, to_launch, detection | Marker separation, accumulated GPU busy cycles, first launch minus start marker, accumulated delay from observed busy falling to returned done status |
| checksum_cycle, gpu_finish_cycle | Successful checksum branch and last observed falling busy edge, relative to the start marker. A missing event is recorded as −1 |
| pre_marker, post_marker | Non-reset testbench cycles through first marker, and second marker through validation marker. Their sum with job cycles gives time through validation |
| active_lanes, lane_slots | Enabled lanes summed on issue, and 16 times issued instructions. Dividing active lanes by 16 times busy cycles includes instruction and memory stalls |
| read_words / read_lines, store_words / store_lines | Unique requested offsets on accepted lines and number of lines. Divide words by 16 times lines for fill. Duplicate lane reads of the same word count once |
| cpu_wait, gpu_wait | Client presents a data request and receives no ready. Includes response bubbles |
| cpu_lost_grant, gpu_lost_grant | A contending requester is denied on an edge where the other requester wins |
| both_valid, overlap_conflicts | Cycles with simultaneous CPU/GPU demand, and the subset with overlap in the actual requested words. Includes cycles with outstanding responses |
| eligible, conflicts, dual | Simultaneous demand on a grant-capable edge, its subset with true word-bank overlap, and actual co-grants. Conservative read reservations can exceed true demand |
| cpu_offered, cpu_accepted, host_grants, status_reads | CPU data-valid cycles including retries, data handshakes, data handshakes while GPU busy and status handshakes while GPU busy |
| dma_busy, dma_h2d, dma_d2h, dma_reads, dma_writes, copy_words | DMA active cycles total and by direction, accepted source reads, accepted destination writes, and CPU-copy device-aperture handshakes |

Every row in the full CSV includes its generated configuration and a content key derived from RTL build identity, firmware, oracle and experiment parameters. Divide dual by eligible minus conflicts to obtain utilization of true disjoint opportunities. A zero denominator is left empty. The normalized throughput table uses the same 100 MHz frequency and the routed addition-build LUT count for each architecture. Throughput per LUT for another kernel is therefore conditional on that implementation's resource count. [Raw cycles](results/full.csv) · [Derived counters](results/metrics.csv)

From the repository root with Python 3, pandas, NumPy, Matplotlib, Verilator and Icarus installed:

```bash
make test lint research-memory-test
make uvm XSIM_BIN=/path/to/Vivado/bin
make research-full
make research-residency research-arithmetic research-dma-formal
python3 research/bank_study/traffic.py
python3 research/bank_study/run.py full --mode precise --policy read --kernel mat16 --bank 7 --output /tmp/matrix-bank7.csv
make research-plots
python3 research/bank_study/check_results.py
```

For a clean rebuild of the physical evidence, source the Vivado 2025.2 environment, then run the commands below from the repository root. The physical driver stages sources in a temporary path so Vivado can resolve ROM parameters even when the checkout path contains spaces. The routed checkpoints stay in build/bank_physical. The archive contains reports and ROMs.

```bash
bash research/bank_study/physical.sh scalar split dma uma conservative precise
bash research/bank_study/power.sh scalar split dma uma conservative precise
python3 research/bank_study/physical_results.py
bash research/bank_study/job_gate_power.sh scalar split dma uma conservative precise
python3 research/bank_study/gate_results.py
make research-plots
```

Run `bash research/bank_study/gate.sh` to reproduce the separate precise-mode SDF check. A failed check exits nonzero. The gate power experiment above uses a functional netlist and checks its own outputs independently.

To reproduce the historical table independently, check out the audit commit into a separate working tree, execute `python3 research/bench.py` there and compare its cycles.csv against original/cycles.csv. The public demonstration targets retain their original defaults.

## Publication scope and next experiments

The contribution is a controlled end-to-end comparison of global, store-aware and read/write-aware arbitration against two explicit transfer schemes on a common small FPGA host and accelerator. The strongest application result depends on the host doing concurrent data accesses. Candidate paper structure: introduce the ownership and movement question, define the grant algorithm, establish the polling control, present the DMA and reuse comparisons, show address-pattern wins and losses, then report timing and the limits of the energy estimate. [Related work and comparison boundaries](related-work.md) · [Acceptance checklist and implementation index](CHECKLIST.md)

The 16 KB pool, bounded on-chip workloads, in-order CPU, custom SIMT ISA, narrow arithmetic and sequential word DMA limit external validity. The scalar CPU lacks a hardware multiply in these kernels. Accelerating multiplication therefore changes more than memory organization. The checksum is short, polling consumes CPU cycles, and the current workload images use mostly small positive operands. A board result would require the actual carrier, clock source, voltage standard and pin map, a synchronized reset release, an internal checksum/done/fault register or ILA readout, job marker/cycle probes and comparison with the same ROM and oracle. Confirm those connections before generating a board bitstream. Device rail energy requires a calibrated measurement over repeated jobs with idle power recorded separately.

The most informative further experiments are a burst-capable split DMA with overlap, fair comparisons at multiple independently routed seeds, a bank-count study at a fixed GPU width, and independent long-running CPU work with adjustable compute intensity. These address the largest threats to generalizing the observed crossover and throughput.

## Reading the numerical archive

For a worked example of the wider boundary, the 512-update clean global run spends 19,983 non-reset cycles through input initialization, 1,054 in the measured job and 9,221 from output readiness through validation. A system powered only for this one boot would experience 30,258 cycles through the validation marker. Using the 1,054-cycle interval answers a different question about latency once inputs are available. The prescribed initialization is real CPU firmware in both cases.

The seeded residency data sets yield identical timings for each fixed policy and launch count, despite different data values. In the fixed-arrival random bank experiment, the precise controller at maximum offered load with one-word GPU reads completes in 553, 539 and 541 cycles for seeds 17, 1729 and 8041. Variation in bank choice changes arbitration. Data-value variation alone does not change the add instruction stream.
