# CAL resident-interval study

Run commands from the UMA repository root. [Archived results](../../results/cal/) separate RTL sweeps, Vivado reports and the physical KD240 run. The measured images predate the CPU interface refactor. Keep new measurements separate from the archived data.

## Reproduce
Use Linux, Python 3.10+, Verilator 5.020, GNU make, g++, Icarus Verilog and Bash. No Python packages outside the standard library are required for simulation. Use a separate unpacked copy to preserve the reference CSVs. From its root run

    bash research/cal/reproduce.sh

The script rebuilds 16 variants, replaces the CSVs under results/cal/rtl, checks five replays with Icarus, and tests eleven two-bank AXI cases. It does not access a board. Set CAL_WORKERS to control simulation concurrency (default six). Temporary compiler directories need a path without spaces. Run without Python optimization because the checkers use assertions. For an offline audit of archived data run

    python3 research/cal/audit.py
    python3 research/cal/economics.py
    python3 research/cal/kd240/test_driver.py

For original tests use make lint test research-memory-test lane-isa and make research-dma-formal. The Yosys proof is bounded to 12 steps for the original unthrottled DMA. The paced variants were tested in simulation. With Vivado installed use make uvm VIVADO=/path/to/Vivado/bin/vivado. A separate legacy replay uses bash research/stream/build.sh then python3 research/stream/measure.py, model.py and transfer.py from that directory's paths, followed by sha256sum -c results/cal/evidence/legacy.sha256 from the root.

## Data contract
- Workload generation is in workload.py. No optical application is simulated. The state evolves modulo 65536. The reference checks every launch and refuses duplicate states. Scratch reductions use 16 words per block and check their sums. The alternating and triple schedules restart per job. No intermediate results are exported.
- MODE 0 is global arbitration, 1 uses precise masks, and 2 is split DMA with two device slots. BANK_MODE in the SoC itself uses 2 for precise. PORT_GAP adds idle cycles to the two-cycle minimum grant interval for both shared and split ports. DMA_GAP adds cycles to the two-cycle minimum read interval. Responses remain one cycle. The controller and SIMT topology are fixed. The dual-image reports give system costs only.
- With BASED_LAUNCH and RESIDENT_SWAP enabled, launch bits 11:4 are the base line, 19:12 the state displacement and 27:20 the window length in 16-word lines. Bits 31:28 are zero and 3:0 equal one. The caller must supply nonoverlapping, in-bounds windows. Generated programs check capacity. The mapper is optional and assumes trusted firmware. The default launch encoding is unchanged.
- cycles spans accepted markers 1 to 2. total extends from reset release through marker 3. gpu, dma and simultaneous count busy cycles. moved counts device-side DMA beats during GPU execution. words counts DMA writes. checked counts final CPU words. cpu_wait and gpu_wait count asserted memory requests denied a grant. joint counts simultaneous CPU and GPU memory grants, including independent split ports. Counters with the resident prefix cover GPU-busy cycles after the first launch of each job. No stall counts are added to one another. period sums intervals between accepted launches from the second through the last within each job. intervals, shortest and longest describe those intervals.
- protocol.py fixes calibration cells and methods. dependent.csv contains 4224 distinct configurations including calibration and development. decisions.csv and summary.csv compare models. test means long targets withheld from each fit, with per-profile calibration. It does not mean blind transfer to unseen hardware. The same shared measurements support both DMA rates. Loss counts cycles above the measured minimum. Ties count as optimal and the first minimum is the reported win.
- boundary.csv compares 69 adjacent pairs. additional.csv adds 344 runs beyond the fixed grid. stress.py creates alternate.csv and stress.csv. phase.py creates triple.csv and phases.csv. step.py creates step.csv and failure.csv. Each suite has a distinct set of schedules. The step test changes CPU demand at launch nine, beyond the short traces. See cost.csv and economics.csv for calibration accounting including initialization and validation. Ratios are simulated cycles, not wall time or field speedups.
- evidence contains original-run logs or extracts. The earlier seven-file digest covers a separate 450-run baseline. The new AXI tests and Icarus replays are also separate from the 7928 workload simulations. The three injected errors use deliberately incorrect first oracle words. Errors are expected. A separate driver test exercises 176 bad readback or metadata cases using simulated register values.
- The model needs repeatable timing. It does not establish performance for general software traces, real optical traffic, caching, changed lane or warp counts, off-chip DRAM, or variable clock domains. Further testing should include independently sourced workloads and the revised wrapper on hardware.
