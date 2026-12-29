# KD240 resident launch experiments

All eleven dual images passed routed timing at 100 MHz in Vivado 2025.2. The [archived board run](../../../results/cal/) passed all 1,320 trials on PYNQ 3.0.1 with PL0 at 99.999 MHz. This original evidence predates the wrapper refactor. See [refactored builds and capture coverage](../../../results/cal/revalidation/) for the new run. Use the matching KD240_CAL notebook and overlays together. Earlier optical and 26/27 crossover images have different firmware.

## Rebuild and package
Use a Vivado 2025.2 installation with KD240 board files and the repository root. For example

    VIVADO=/path/to/Vivado/bin/vivado bash research/cal/kd240/build.sh mix_cal
    VIVADO=/path/to/Vivado/bin/vivado bash research/cal/kd240/build.sh mix_switch

Each build uses a fresh temporary project. The script targets xck24-ubva530-2LV-c at 100 MHz and copies products under build/cal/kd240/CASE. Require routed nets, no critical DRC issues, nonnegative setup and hold slack, and full clock coverage. Record exact part, tools, placement, LUT, FF, BRAM, DSP and timing for the full image. Inspect timing on the new address mapper and timestamp adder. If timing fails, preserve the failure. Do not compare runs at different clocks as equal latencies.

To build the complete series, set VIVADO to the Vivado executable and use a clean working copy. From the repository root run

    set -e
    for tag in mix_cal mix_switch mix_global mat_switch fir_cal fir_long mat_slow mat_triple mat_phase_a mat_phase_b mat_phase_c
    do
        bash research/cal/kd240/build.sh "$tag"
    done
    python3 research/cal/kd240/release.py build/board-run
    python3 research/cal/kd240/notebook.py build/board-run

Copy the generated board-run folder to writable Jupyter storage. Stop other FPGA clients before running KD240_CAL.ipynb. Run All replaces the active overlay and sets PL0 to nominal 100 MHz. Keep the overlays directory adjacent. Commands 26 and 27 select firmware banks A and B. Actual launch counts vary by image. Save each new capture separately. The original board run had 30 repetitions per bank and system in alternating order. A cold-boot replication remains useful.

## Expected marker cycles from RTL
In each row the first number is shared, the second is overlapping DMA. G denotes global, P denotes precise. Use the exact checks in expected.json, including period, CPU and GPU waits, dual grants and accepted launches. No tolerance is expected for these synchronous integer counters. Host elapsed time is a different metric.

| Image | Policy | Grant / DMA spacing | Bank A | Bank B |
|---|---|---|---|---|
| mix_cal | P | 4 / 2 | R=2 → 3823 / 8072 | R=3 → 5739 / 9524 |
| mix_switch | P | 4 / 2 | R=11 → 21067 / 21140 | R=12 → 22983 / 22592 |
| mix_global | G | 4 / 2 | R=11 → 22651 / 21140 | R=12 → 24711 / 22592 |
| mat_switch | G | 2 / 2 | R=19 → 163929 / 163970 | R=20 → 172557 / 172490 |
| fir_cal | P | 4 / 2 | R=3 → 8119 / 11864 | R=4 → 11255 / 14428 |
| fir_long | P | 4 / 2 | R=13 → 36279 / 36904 | R=22 → 61943 / 59500 |
| mat_slow | P | 4 / 7 | R=22 → 197161 / 197171 | R=23 → 206123 / 205695 |
| mat_triple | P | 3 / 2 | R=8 → 74623 / 71082 | R=31 → 290423 / 267616 |
| mat_phase_a | P | 3 / 2 | R=3 → 28151 / 28364 | R=4 → 37091 / 36908 |
| mat_phase_b | P | 3 / 2 | R=5 → 46475 / 45450 | R=6 → 56299 / 53996 |
| mat_phase_c | P | 3 / 2 | R=7 → 65239 / 62544 | R=8 → 74623 / 71082 |

## Acceptance checks in priority order
1. Use mix_cal to estimate the two candidate times from the R=2 and R=3 marker counts and the R=3 resident period. Use the anchor with matching parity and add (R minus anchor reuse) times the period. Test those predictions on mix_switch. DMA should lose by 73 cycles at 11 and win by 391 at 12. Check mix_global to show that comparing with global alone would select DMA too early. DMA counts should match across those two images.
2. Use mat_switch to check the native unthrottled path at 19 and 20 launches. Use mat_slow to check the deliberately paced engine. These use different port settings and shared policies. Do not attribute the entire difference between them to a single parameter.
3. Use fir_cal and fir_long to verify the alternating CPU schedule. Predict R=13 from T(3)+5C(2) and R=22 from T(4)+9C(2), where C(2) is the period counter at R=4 for that design.
4. Use mat_triple to check the long schedule and the R=8 interval counter. This is a counter and readback check. It does not by itself supply all six calibration anchors. To reproduce the full three-phase fit on silicon, use mat_phase_a, mat_phase_b and mat_phase_c for R=3/4, 5/6 and 7/8. Compare the R=31 observation with T(7)+4C(6).
5. Archive all passing and failing traces, timing and utilization reports, firmware and bitstream hashes, board identity and PYNQ version. A stale count, bad output, or mismatch in even one marker invalidates that case until explained. A hardware agreement on these selected cases does not verify the remaining grid.

After collecting all 11 images, run python3 research/cal/kd240/compare.py captures/*.jsonl from the experiment root. It checks the captures against the saved expected values and recomputes predictions from the logged counters. Use normal Python with assertions enabled.
