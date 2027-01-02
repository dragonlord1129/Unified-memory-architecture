# Limits of one extra recurrence check

This retrospective replay uses simulated marker times. The [fixed rule](../../../research/cal/v10/diagnostic.md) uses exactly one extra run per candidate at the first extrapolated count, 5 or 9. A nonzero residual in any candidate flags that profile. Passing is a consistency check at one count. All reported target counts exclude that measurement.

| Study | Accepted profiles / total | Later targets on accepted profiles / all later targets | Timing errors among accepted | Ranking misses among accepted |
|---|---:|---:|---:|---:|
| Alternating priority | 96/96 | 720/720 | 0 | 0 |
| CPU first | 96/96 | 720/720 | 0 | 0 |
| Serial processor | 96/96 | 720/720 | 0 | 0 |
| Fixed service, 4/2 | 12/12 | 90/90 | 0 | 0 |
| Every fifth grant | 3/12 | 23/90 | 14 | 0 |
| Burst | 1/12 | 7/90 | 0 | 0 |
| Seeded stalls | 0/12 | 0/90 | — | — |
| Periodic filters | 72/72 | 648/648 | 0 | 0 |
| Irregular filters | 120/288 | 1,080/2,592 | 1,008 | 56 |
| Demand changes at launch 9 | 24/24 | 216/216 | 216 | 36 |
| Demand changes at launch 17 | 24/24 | 216/216 | 120 | 20 |

The serial processor and four service comparisons use P and D. All other studies use G, P and D. The 4/2 fixed row is a subset of the alternating grid with G excluded. Profiles from different studies can share simulated runs. A timing error means that at least one candidate's predicted time was wrong. Tied measured winners are accepted.

With seeded stalls the check would require direct simulation for every later decision. Its rejection of all three missed decisions comes at the cost of rejecting all 87 correct ones as well. The early trace contains no evidence of a later workload change. On the launch-17 change all 24 checks passed at launch 5, yet 8 profiles later produced a ranking miss. In the full grid of 216 targets, 96 precede the change and 120 follow it. All 20 misses are after the change, with a maximum penalty of 13.31%.

Run `python3 -B research/cal/v10/diagnostic.py` from the repository root to reproduce and compare [per-profile output](diagnostic_profiles.csv) and [summary counts](diagnostic_summary.csv). Use `--save` to refresh both files. The CSV fields gap and pace preserve the simulator parameters. Add two to each to obtain the grant and DMA spacings in cycles. Errors, leads and residuals are in cycles. The lead is the second-lowest predicted candidate time minus the minimum, so two tied shared designs can give a zero lead. Blank values indicate that the event never occurred or that there were no applicable rows.
