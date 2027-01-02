# CAL v10 evidence

[Replay instructions](../../../research/cal/v10/) · [Measurement definitions](../../../research/cal/v10/pairs.md) · [Scope of the diagnostic](diagnostic.md)

| Evidence | Interpretation |
|---|---|
| [Pair and anchor summaries](pairs.csv), [all misses](pairs_misses.csv) | Fixed-service comparisons on the pipelined and serial CPUs, with overlapping subgroup rows |
| [Timed sweeps](wall.csv) | 40 sweeps, 17,760 simulated batches including repetitions. Each ratio in the manuscript divides medians from the same five rounds. |
| [Dense extension](dense.csv), [scores](dense_scores.csv) | Direct RTL at previously skipped launch counts and complete integer-grid predictions. The gap numerator divided by scale gives the predicted gap in cycles. |
| [Integer DMA intervals](intervals.csv) | For each anchor the first and last winning counts are inclusive, with stride six. Empty endpoints indicate no strict DMA win within the evaluated range. |
| [PicoRV32 cycles](pico/stream.csv), [scores](pico/scores.csv) | Independent streaming fixture. Poll 0 indicates blocking completion and poll 1 indicates a software loop. Spacing 0 denotes the shared case. CPU accesses stall the shared filter. Each error is the larger absolute cycle error, and loss is excess cycles for the chosen design. |
| [Check outcomes](diagnostic_summary.csv), [profiles](diagnostic_profiles.csv) | Retrospective first-extrapolation test with the probe excluded from evaluation |
| [KD240 results](../v9/) | Archived 52 settings, 30 rounds each. No new board design in v10. |

A two-point line estimates recurring cost. Anchor correction adds the phase-specific offset. For the five-launch serial matrix case, the P and D offsets are −1,398 and +10 cycles, respectively. Their difference moves the predicted gap from −376 to +1,032 cycles. CPU-phase anchors alone match the separate streaming system, whose copy setup is independent of buffer choice.

[Same-budget OLS control](equal_budget.csv) uses all seven calibration counts in the dense three-phase study. A single fitted line per design misranks 18 choices and locates 19 of 36 switches exactly. This retrospective comparison holds the simulation inputs fixed.
