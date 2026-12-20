# Acceptance and implementation index

## Acceptance review

| Criterion | Status | Evidence or remaining scope |
|---|---|---|
| Original architecture remains reproducible | PASS | Default global mode, legacy firmware and baseline commit recorded |
| Original 84-row suite rerun | PASS | Original CSV matches byte for byte |
| Original polling preserved | PASS | Legacy ROM policy and reproduction |
| Status-only polling | PASS | Matched matrix yields 4,267 host and 4,248 GPU cycles |
| Controlled host traffic | PASS | Read/write/mixed firmware, two fixed scratch banks and fixed-arrival bank-pattern microbenchmarks |
| Useful concurrent CPU workload | PASS | Checksum of 16 independent words, checked before successful completion |
| Synthesizable DMA transfers | PASS | Word-stream oracle, ready/response tests and routed DMA build |
| Matched CPU-copy and DMA volumes | PASS | Transfer counts in results/full.csv and asserted per-version volumes |
| Global arbitration selectable | PASS | Default BANK_MODE=0 |
| Concurrent bank-aware access | PASS | Conservative and precise variants |
| Precise GPU load demand | PASS | Coalescer checks, including duplicated load offset, sparse masks, two lines and stalled requests |
| Disjoint grants | PASS | Word-array scoreboard and fixed traffic with opposite banks |
| Same-bank serialization | PASS | Directed conflict traces and randomized scoreboard |
| Fairness tested | PASS | Alternating winners on sustained conflicts. Maximum denial of three cycles in the fixed-arrival test |
| Directed and randomized regression | PASS | Integration, UVM, DMA and 30 randomized controller configurations |
| Benchmark output oracle | PASS | All logical outputs checked, including untouched stride words and intermediate residency versions |
| Counter validation | PARTIAL | Launch/response, data, arbitration and volume invariants and XSim marker duration checked. CPU checksum and GPU completion timestamped. A full cycle-category reconciliation for arbitrary overlapping tasks remains open |
| Reuse | PASS | Four residency/visibility policies, six repeat counts, three seeds, five accelerator modes |
| Alignment and stride | PASS | All sixteen word offsets and nine access strides; historical stride results preserved |
| Matched architecture comparisons | PASS | Clean shared/split runs, identical GPU work and input-ready to host-visible timing |
| Scalability | PARTIAL | Five controller depths and offered-load sweeps. Integrated capacity and physical bank-count sweeps remain open |
| FPGA scripts support variants | PASS | All six K24 designs synthesized and routed |
| FPGA evidence and pending work distinguished | PASS | Static timing, simulator observations, unassigned physical I/O and absent board measurements documented |
| Power estimates labeled | PASS | Separate vectorless/RTL-SAIF numbers, trace interval and match counts. Small dynamic differences are unresolved |
| Quantitative figures traceable | PASS | analysis.py reads saved CSVs or regression output; architecture.dot is descriptive |
| Documentation reflects implementation | PASS | Report, raw artifact links and reproduction commands |
| Limitations recorded | PASS | Ownership model, specialized ROMs, capacity, coalescing, power and physical validation boundaries |
| Existing functionality | PASS | Existing test/lint/UVM targets and the historical suite exercised |

## Evidence outside the main checklist

| Experiment | Status | Scope |
|---|---|---|
| Physical board execution and rail energy | BLOCKED | No confirmed carrier, board pin mapping or authorized connected target |
| Formal verification | PARTIAL | Twelve-step Yosys SAT verification for DMA safety and protocol properties. An unbounded proof and bank-array proof remain open |
| Multiple independent placement seeds and constraint-led reroutes | NOT RUN | Current frequency brackets use one routed placement per variant |
| Concurrent transfer/compute baseline | NOT RUN | Current DMA comparison deliberately uses dependent sequential transfers |
| Signed and overflow behavior | PARTIAL | 192 checked boundary results for add/multiply, including truncation and modular wrap. Exhaustive arithmetic and ISA conformance remain open |
| Application with explicit independent CPU completion timestamp | PASS | Successful checksum branch, GPU finish time and joint makespan captured |
| Revised Precise max SDF | PASS | [100 MHz and 157.978 MHz](../../results/ieee_esl_repro.md), 16 readbacks, 60 cycles, zero timing violations |
| Original maximum-delay timing simulation | FAIL | K24 precise at 100 MHz reached the first marker and asserted busy but produced no readback within 12 µs. XSim reported 75 pulse-width violations. Historical XC7 SDF attempt also timed out |
| Matched routed functional activity study | PASS | All six routed images returned all 16 correct words. Net matching was 63.1–64.5% for accelerators and 87.2% for scalar. No board rail measurements |

## Source and artifact index

| Files | Role |
|---|---|
| rtl/uma_soc.sv, rtl/split_sram.sv | Select real architecture variants, decode MMIO, route data and reserve DMA ports |
| rtl/copy_dma.sv | Descriptor validation, handshake tracking and buffered, bidirectional word transfer |
| rtl/shared_sram.sv | Demand gating, round-robin arbitration, per-bank row choice and independently tagged responses |
| rtl/gpu/memory_scheduler.sv, rtl/gpu/gpu_top.sv | Construct and carry read-offset mask separately from packed store enables |
| tests/coalescer_tb.sv | Stalled load/store, multiple lines, broadcast read and lane scatter |
| tests/bank_concurrency_tb.sv, tests/copy_dma_tb.sv, tests/split_dma_concurrency_tb.sv, tests/controller_traffic_tb.sv | Independent memory scoreboard, streamed DMA checker, held CPU request during DMA and queued fixed-arrival traffic |
| research/firmware.py | ROM assembly, independent kernel oracles, controlled host traffic, reduction and residency |
| research/benchmark_tb.sv | Marker timing, handshake counters, readback and version validation |
| Makefile, research/bank_study/run.py | Public experiment commands, parameter selection, configuration-specific compilation and cached checked runs |
| research/bank_study/residency.py, traffic.py | Seeded multi-launch and fixed-arrival memory experiments |
| research/route.tcl, research/bank_study/physical.sh | Matched ROM and architecture selection for placement and routing |
| research/bank_study/power_window.sv, window.tcl, power.sh, power.tcl, physical_results.py | Marker-bounded RTL switching trace, routed power estimation, report extraction and preservation |
| research/bank_study/export_timing.tcl, gate_tb.sv, gate.sh, gate_probes.tcl, gate_trace.py | Routed K24 maximum-delay simulation and result probes |
| research/bank_study/job_gate_tb.sv, job_gate_power.sh, gate_activity.tcl, gate_results.py | Verify routed job intervals and retirements, collect functional activity, archive power reports |
| research/bank_study/arithmetic.py, check_results.py, tests/copy_dma_formal.sv, research/bank_study/dma_formal.ys | Boundary-value CPU/GPU tests, cross-checking and bounded DMA proof |
| research/bank_study/analysis.py, architecture.dot | Derived tables, charts and system drawing |
| research/bank_study/original, results, figures | Historical provenance, new measurements, archived reports and figure exports |

The trial grid is deterministic and filtered by the selected group. Scalar excludes accelerator-only host policies. Stateful strided updates have a dedicated single-launch oracle. The residency tests use a stateless vector kernel with independent versions. Unsupported variants and empty filtered selections raise errors. Large temporary simulator products and routed checkpoints belong in build/.
