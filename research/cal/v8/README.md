# CAL v8 experiment guide

[RTL](../../../rtl/) · [Measurements](../../../results/cal/v8/) · [Original hardware campaign](../../../results/cal/v6/) · [Phase study](../../../results/cal/v5/)

These are retrospective controls. The 75 crossover cases are exactly the disjoint secondary selection archived in v5, not another independent prediction lock. Run commands at the checkout root with Python 3.11+ and assertions enabled.

## Read-only checks

```sh
bash research/cal/v8/replay.sh
```

The replay audits the [executed notebook campaign](../../../results/cal/v8/Executed.ipynb) against the image manifest, reference word digests, counters and AXI simulations. The check compares the original and padded firmware at 126 settings, rescoring the two-run lines against the same 75 measured RTL gaps. Each pair gets two batches per candidate. Their durations differ. Address counts refer to instructions that load the source and destination pointers, not to complete program instruction counts. The original generator and its forecast locks are untouched. The separate CPU-period timing baseline substitutes the CPU period for the joint period in both the slope and anchor. Unlike the earlier CPU counter it uses batch totals only.

## Regenerate the experiments

Use a disposable copy. These commands replace experiment tables in that copy. The target benchmark creates its output exclusively, so move the existing target.csv outside the copy first. Use Verilator 5.020, Make and a C++ compiler.

```sh
bash research/cal/build.sh
python3 -B research/cal/v8/original.py
python3 -B research/cal/v8/terminal.py --run
python3 -B research/cal/v8/address_check.py --save
python3 -B research/cal/v8/stalls.py --run
python3 -B research/cal/v8/processor.py --run
python3 -B research/cal/v8/target.py --run
python3 -B research/cal/v8/figures.py build/v8/plots
```

The last command requires Matplotlib. For legacy calibration and measurements see [v5](../v5/) and [v6](../v6/). The six-worker benchmark includes firmware, reference generation, new simulation processes, parsing and selection. Compilation is excluded. Seven seeded, randomized rounds cover the same 48 profiles and reuse shared simulations across DMA speeds. Relative costs from period.py use simulated cycles per profile. They are distinct from wall times.

The serial processor implements only ADDI, ADD, SUB, BEQ, LW and SW. It traps unsupported operations. It replaces the pipeline in a temporary RTL copy and uses the original memory, accelerator, oracle and launch firmware. The SRAM experiments instead use the original processor and delay grants on each physical port. Periodic delays occur on grant 5 of 5, burst delays on grants 13–16 of 16, and seeded delays when the bottom two bits of the 16-bit register are zero. Each register starts at 0xb41d, shifts left with feedback from bits 15, 13, 12 and 10, and advances only on an accepted grant. Simultaneous requests sharing a grant advance once. Response latency is unchanged. These are simulations, not KD240 measurements.

## Vivado and KD240

Use Vivado 2025.2 with K24 support. Build the baseline Verilator models first. The preflight compares both complete AXI paths against the independent static-mode testbench. Never combine a v6 overlay and v8 firmware records.

```sh
set -e
for name in cal12 cross3_67 cross68_69; do
    bash research/cal/v8/build.sh "$name"
    bash research/cal/v8/preflight.sh "$name"
done
python3 -B research/cal/v8/kit.py
python3 -B research/cal/v8/test_kit.py
```

The packager checks timing, route completion, error severity, addresses, board clock, bitstream headers, source identity and 12 AXI results. The offline notebook test uses temporary simulated replies and rejects a corrupted timing record. It never programs hardware. Follow [the board instructions](board.txt) for the actual run. Run `python3 -B research/cal/v8/audit.py PATH_TO_EXTRACTED_CAPTURE` against the manifest from the same kit. Regenerated bitstreams can have different hashes.
