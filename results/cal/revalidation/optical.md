# Reducing optical frame overhead on the KD240

We retained the existing optical bitstream and changed how the ARM processor drives it. Each frame produces 512 complex outputs. A tile processes 128 outputs with four taps for each of four real products. Across 512 tiles a frame still launches 512 hardware batches and reads 262,144 result words.

## Why tile order matters

The samples for a tile start at output block offset plus tap offset. For example, (block 0, tap 128) and (block 128, tap 0) need the same samples and different coefficients. There are only 224 distinct starts for the 512 tiles. The grouped driver schedules equal starts consecutively. It retains the input words in the programmable logic, caches the previous values on the ARM and rewrites only changes. The first tile of each frame writes every input. A native call handles the full frame, including polling, checking completion and accumulating partial sums in 64 bits. Transfers still use AXI4-Lite.

| Method | UMA median ms | Overlapping DMA median ms | Median input word writes per frame |
|---|---:|---:|---:|
| Python tile loop | 297.636 | 302.024 | 276,480 |
| Native frame call, original order | 170.999 | 174.758 | 274,204 |
| Native frame call, grouped windows | 151.996 | 155.870 | 124,564 |
| Fixed-point ARM NumPy | 5.442 | — | 0 |

The grouped UMA path cuts input writes by 54.9% and frame time by 48.9% relative to the Python UMA loop. Switching to native code also removes per-tile diagnostic reads, so the first reduction combines several changes. Comparing the two native orders isolates scheduling. Grouping saves a paired median of 19.03 ms on UMA. Grouped UMA saves 3.86 ms compared with grouped overlap. ARM-only NumPy remains about 28 times faster than grouped UMA. These data support a driver improvement, not an application-level FPGA speedup over the CPU.

## Protocol and scope

[Raw measurements](frames.json) cover one synthetic optical frame and 23 random quantized stress inputs with the same filter on PYNQ 3.0.1 at 99.999 MHz. After two warmups, each input ran once per method in randomized order. The benchmark checked all 1,024 integer components against fixed-point NumPy for every path. It starts with quantized arrays, includes preparation of tile data, I/O, reconstruction and decoding, and excludes signal generation, compilation, programming and validation. The [pilot](pilot.json) tested five methods before grouping and is excluded from the table.

Resampling the 24 paired differences 20,000 times gives descriptive 95% percentile intervals of 18.91–19.11 ms for grouping versus the original native order on UMA and 3.81–3.92 ms for grouped overlap minus grouped UMA. These describe within-session variability on this input set. They do not cover variation across boards, reboots or real optical channels.

## Reproduce

Run `python3 fpga/pynq/check_frames.py` locally with NumPy to replay input hashes, randomized method order, predicted input-write counts and paired summaries.

To run on a KD240, restore the pinned optical overlay with `python3 fpga/pynq/restore_demo.py`. Copy optical.bit, optical.hwh, arm_baseline.py, resident_frame.py and resident_frame.c into one fresh writable board directory. Stop other FPGA clients and use the PYNQ environment with GCC. Run `python3 resident_frame.py` in that directory. It programs the FPGA and writes frame_result.json. Preserve the original capture separately.
