# Separate RTL transfer test

These choices precede inspecting any target timings for this system. This is a new
extension of a previously developed rule, not a preregistered study. Retain every
configuration, including ties, failure cases and profiles without crossings.

- Unmodified external PicoRV32, separate program ROM, scalar three-tap streaming
  smoother, CPU-first shared single port or private scratchpad with explicit DMA.
  This fixture has its own firmware, memory, launch control and testbench. No SIMT,
  internal RISC-V implementation, SRAM arbiter, DMA engine or timing model is reused.
- Single job. Zero history at each launch, 32, 64 or 96 unsigned samples.
  Filter each sample with [1,2,1]/4 and nearest-integer rounding. Alternate buffers.
  PicoRV32 checksums a disjoint vector by executing b loads and additions per unit
  of scheduled demand, with b in {2,4,8}. Schedule multipliers repeat (1,3,2,4)
  or (2,1,4,3,5). Use a blocking status read or a software polling loop.
  DMA copies one word per 1 or 3 cycles on upload and return. No parity-dependent
  setup penalty is added. Fixed memory service, no grant stalls injected.
- For each of the 72 settings, calibrate at 2 through L+2 and check at L+3.
  Score R in {14,17,21,26,32,41,53,68,81} for all settings, independently
  of the check. Lower cycle count wins, ties in prediction favor shared.
  Measure adjacent, CPU-period and joint-period lines and both sets of anchors.
  A timing failure means either candidate is inexact. Count ranking misses only
  when the selected design is strictly slower. Compare all output words, CPU sums,
  copy volume and launch counts. Count actual RTL runs separately from decisions.
