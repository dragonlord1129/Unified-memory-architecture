# CPU, GPU and shared-memory activity in RTL simulation

Python drives the existing self-checking RTL tests and plots the signals sampled by a passive simulation monitor. There are two experiments. The benchmark firmware times a complete job on each architecture. The demonstration firmware runs two launches and exposes individual module signals at every rising edge while the GPU is busy.

## System performance

![CPU-visible cycles on the three architectures](results/system-cycles.png)

Shorter bars mean the CPU can use the result sooner. All panels use the same cycle scale. Measurements include launch, polling and CPU buffer copies where needed. Common initialization and final readback checks fall outside the timed interval. The split design has two 8 KB memory regions and moves buffers with CPU instructions. The shared design uses one 16 KB SRAM. For 512 strided updates the CPU-only loop takes 8,712 cycles, copying plus GPU computation takes 31,782, and shared memory takes 1,157. The split design performs 2,560 CPU copy-window word transfers in this case.

![GPU lane use, store density and waiting on four benchmark kernels](results/kernel-activity.png)

Each panel uses a different denominator. Lane activity counts enabled lanes on issued non-halt instructions, including memory and control instructions. One busy cycle supplies 16 potential lane slots. Store density measures words enabled per accepted store line. GPU wait measures the fraction of busy cycles with a valid line request awaiting acceptance. It includes port backpressure. The raw counters also distinguish cycles when the CPU won a simultaneous request. Matrix multiplication fills its store lines and still spends 1,033 busy cycles waiting for line acceptance. Strided updates fill half of each store line and see the largest end-to-end benefit from eliminating copies.

## Individual module activity

![The first addition launch sampled one clock edge at a time](results/addition-timeline.png)

Read the rows vertically to see which events coincide. The CPU pipeline holds on 16 of 41 busy edges and accepts four status reads. On the GPU, the first two memory instructions fetch the operands. The register file sees two load writeback enables and one arithmetic writeback enable. The SRAM accepts one output line. A read or write counts when valid and ready are both asserted. The status register is a separate address from the SRAM. Blank cells indicate an inactive signal on that edge.

![Warp issues and memory scheduler state occupancy](results/scheduler-activity.png)

The first two demos issue four non-halt warp instructions apiece, all from warp 0. The 4 × 4 matrix demo issues 56 from each of four warps. The memory scheduler spends 249 of the matrix demo’s 978 busy cycles presenting a line request. Of these, 96 end in a handshake (80 reads and 16 writes) and 153 are waiting cycles. “Await grant” includes the handshake edge. The state chart partitions time into mutually exclusive states. Activity rows in the timeline can overlap. A register write-enable is a module event and does not measure switching energy.

## Reproduce the figures

From the repository root, run:

```sh
python3 research/activity/run.py
```

Requirements are Python 3, NumPy, Matplotlib, Icarus Verilog with vvp, Verilator and its C++ build tools. To regenerate the module traces and figures using an existing benchmark run:

```sh
python3 research/activity/run.py --cycles research/results/cycles.csv
```

Three directed tests check CPU stalls and forwarding, two-line coalescing under backpressure, and shared SRAM arbitration, byte-address bounds and masked writes. Three integration tests each run two launches and check 32 CPU readbacks. The Verilator benchmark comprises 28 cases per architecture. Its 10,443 readback checks are separate from the three demo tests.

[Run results](results/checks.txt) · [All 84 benchmark rows](results/cycles.csv) · [Per-launch module counts](results/module-counts.csv) · [Addition trace](results/add-trace.csv) · [Element-wise product trace](results/dot-trace.csv) · [Matrix trace](results/mul-trace.csv)

Each figure also has a vector PDF in the results directory. The probe runs alongside the testbench and samples pre-update signals at rising edges. Its first cycle is the first edge with busy high. Demo busy cycles and benchmark host cycles use different timing boundaries and firmware. These measurements describe simulated RTL activity.
