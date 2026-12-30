# Mock review of the revised IEEE Computer Architecture Letters manuscript

**Predicting Shared SRAM and DMA Crossovers From Resident Launch Intervals**

**Recommendation — Weak reject, with a credible path to acceptance.** This is an independent mock review. I would revise before submitting. The measurements establish a reproducible result on the implemented machine. The remaining question is whether the counter offers a useful advantage over inexpensive timing-only methods across a broader class of schedules.

## What the paper establishes

The authors separate recurrent launch intervals from final-buffer costs in a dependent computation. They compare a single-grant SRAM, disjoint bank grants and a split memory with overlapping DMA. The strongest example is the mixed workload at eleven launches. DMA beats global arbitration by 1,511 cycles yet loses to precise arbitration by 73. A designer using the simpler shared baseline would choose a different architecture.

The most convincing evidence is the combination of a negative control and physical replication. An unannounced increase in CPU work breaks 54 of 192 decisions. On the KD240, 11 images pass timing at 100 MHz. The logs contain 44 conditions, 30 repetitions each. Five target settings yield ten exact marker-time predictions. Three paired boundary probes show opposite signs at adjacent reuse counts. The two matrix boundary probes test signs separately from the matrix prediction at 31. That distinction is essential.

## Major concerns, in order of impact

1. **Incremental contribution.** Once the period and boundary state are assumed, the linear recurrence follows directly. A two-total fit wins 439 of 440 untied fixed-demand decisions. Its only miss costs 79 cycles. Least squares and the proposed counter both win all 440. The most valuable contribution is a lower cost to collect equivalent evidence. Quantify when that saving offsets the hardware and integration costs. Compare against period-matched timing-only fits under equal profiling budgets, including the cost of choosing a period. Explain the difference from periodic simulation and accelerator invocation work, including [Mozart](https://rsim.cs.illinois.edu/Pubs/24-PACT-Mozart.pdf) and [Cohmeleon](https://doi.org/10.1145/3466752.3480065).

2. **The board tests reproduce selected RTL results.** The authors knew the deterministic targets before collecting the hardware data. Thirty identical runs demonstrate repeatability. They cannot establish predictive generalization. Freeze the method and its fallback rules, then reserve whole workload families or firmware schedules for a blind evaluation. Include counterexamples with data-dependent CPU branches, changed bank alignment and nonperiodic arrivals. Report distinct calibrations, unique winners, ties, wrong decisions, worst loss and the fraction sent to direct measurement.

3. **Implementation cost remains confounded.** The dual-overlay table includes both systems, the interconnect and monitoring. It cannot assign a LUT cost to a particular policy. Build matched single-system G, P and D variants with the same firmware, constraints and instrumentation. Repeat with the interval counter disabled. Report incremental LUTs, FFs, DSPs, BRAM, timing and build-to-build variation. The smallest hold margin of 8 ps passes static timing but leaves little room for implementation changes. Reroute the refactored wrapper before attaching these measurements to the new source revision.

4. **Application relevance.** The physical mixed example saves about 0.73 microseconds on chip while the host measurement takes about 5 milliseconds. In the separate optical test, the identical integer digest makes the ARM comparison particularly compelling. CPU NumPy takes 5.314 ms versus 300.293 ms with shared SRAM. About 79% of the latter interval falls outside the FPGA. The measured 1.23% latency difference versus overlapped DMA is descriptive. Six FPGA frames and a separate CPU session do not support a statistically reliable speedup claim. Keep the focus on architecture screening. For a system-performance claim, use a bulk interface or resident pipeline, alternate the competing implementations in the same session, and measure useful work from the same input and output boundaries. Report paired differences and uncertainty across independent frames.

5. **Reproducibility and scope.** The included data are sufficient to audit the headline counts. Preserve the original HDL snapshot, generated ROMs, constraints, board image hashes, driver, and pre-refactor wrapper separately from the subsequent engineering commit. State the timer boundaries and preselected cases in any artifact description. The full grid covers six controlled kernels with fixed instruction streams and small on-chip memories. Avoid predictions for caches, external memory or arbitrary programs.

## Changes most likely to alter the recommendation

First, supply an equal-budget timing-only comparison and a blinded evaluation in which the interval method either saves measured profiling time or avoids meaningful loss. Second, quantify the incremental monitor cost. Third, demonstrate one host-efficient use case if the paper retains an application-performance claim. A robust negative result is preferable to omitting the ARM comparison.

## Submission checks

The four-page draft includes five tables and three figures. Confirm institutional affiliations, the corresponding author's email, funding and applicable disclosures. The byline alone does not supply these details. Keep the manuscript and this review private. The engineering repository is a later revision and should not be described as the exact bitstream source.
