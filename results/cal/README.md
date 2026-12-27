# Resident launch measurements

The experiments compare global shared SRAM (G), disjoint-bank grants (P) and split memory with overlapped DMA (D). Positive differences in [gaps.csv](kd240/capture/gaps.csv) favor sharing. They count cycles between firmware markers.

| Pair on KD240 | Lower reuse | D minus shared | Higher reuse | D minus shared |
|---|---:|---:|---:|---:|
| Mixed, P | 11 | +73 | 12 | −391 |
| Matrix, G | 19 | +41 | 20 | −67 |
| Paced matrix, P | 22 | +10 | 23 | −428 |

Changing both port timing and arbitration prevents attributing the two matrix boundaries to either change alone. Ten [predicted marker times](kd240/capture/predictions.csv) matched the measured times for two systems at five selected targets. These are different checks from the three adjacent comparisons above. The RTL study informed target selection.

## Evidence by stage

- [RTL grid and selectors](rtl/summary.csv) — 7,928 simulations across five suites. For fixed demand there are 768 test decisions with 328 ties. The interval model and least squares each select all 440 unique winners. The two-total baseline at 2 and 3 selects 439. See [calibration costs](rtl/cost.csv), [failure cases](rtl/failure.csv) and [test logs](evidence/).
- [Vivado 2025.2](vivado/implementation.csv) — all eleven dual designs routed at 100 MHz with zero negative slack. Worst setup margin +0.319 ns, hold +0.008 ns. Each image uses 32 DSPs and 11 BRAM tiles. Counts include both systems and AXI. Each has 129 warnings, including 128 DSP pipeline advisories. [Reports](vivado/reports/) omit the workstation hostname.
- [KD240 capture](kd240/capture/) — PYNQ 3.0.1, PL0 readback 99.999 MHz. All 1,320 trials checked 512 words each. The JSONL logs store digests and counters. [Expected values](kd240/expected/) come from software and RTL. [Measured summaries](kd240/capture/summary.csv) include host time separately from marker time. The [executed notebook](kd240/Executed.ipynb) records the run. It requires matched overlays for a fresh execution.
- [Manifest](kd240/manifest.json) — SHA-256 for each bitstream, hardware description and reference file. The [source patch](provenance/rtl-from-34a24d0.patch) preserves the pre-refactor RTL delta against commit 34a24d0. Apply only to a separate checkout of that revision. The later wrapper refactor in 51933f8 passed simulation. A new route and board run are needed to claim these measurements for that revision.

## Verify without a board

From the repository root, run the commands below with Python 3.10 or later and assertions enabled.

    python3 research/cal/kd240/check_archive.py
    python3 research/cal/kd240/test_driver.py

The first compares the reports, manifest, capture metadata, trial counters, output digests, medians and predictions. It checks recorded bitstream fingerprints. Only a copy of the actual overlay package can validate binary contents. The second uses synthetic register values for fault injection. See the [reproduction guide](../../research/cal/) for simulation and [board instructions](../../research/cal/kd240/) for hardware.
