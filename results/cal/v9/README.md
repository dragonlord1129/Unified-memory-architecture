# CAL v9 measurements

[Executed notebook](CAL_v9.ipynb) · [Reproduction](../../../research/cal/v9/) · [Hardware kit](https://github.com/dragonlord1129/Unified-memory-architecture/releases/download/uma-cal-v9/KD240_CAL_v9.zip)

The ten fresh KD240 logs in capture cover 840 phase and arbitration batches, 360 original centered-difference batches and 360 padded batches. All 660,480 words passed. Each log starts with overlay hashes and clock information. Subsequent lines hold per-round counters and a digest of the readback. A repeated batch tests consistency.

The independent host study in adjacent.csv compares measured and predicted cycles for global sharing (G), precise sharing (P) and split DMA (D). A and C denote alternating and CPU-first priority. Predicted ties favor G, P, D in order. Any actual minimum is correct. Loss is excess cycles over the measured minimum divided by that minimum. The adjacent line missed 126 of 1,632 decisions, 94 above 1%, 63 above 2%, and 27 above 5%. The maximum loss was 16.90%. Matched estimates reproduced all three cycle counts on this fixed-service grid.
