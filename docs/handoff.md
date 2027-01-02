# Project handoff

Start with the [main README](../README.md). The integrated RTL and its firmware live here. The standalone GPU and RISC-V processor repositories have separate histories.

## CAL v10 status

Start with [the reproduction steps](../research/cal/v10/) and [the data](../results/cal/v10/). The dense sweep covers every integer from 9 through 93 in 48 three-phase alternating-priority profiles. It includes the original 432 decisions. The two-run joint pair misplaces eight of 36 switches and the anchored intervals recover all 36. The separate PicoRV32 fixture is simulation only. V10 retains the single physical v9 notebook. No submission has been made.

## CAL v9 status

[Paper](../papers/CAL-v9/) · [Replay guide](../research/cal/v9/) · [Single executed notebook](../results/cal/v9/CAL_v9.ipynb). The latest rerun matches all 5,376 host records and all 1,560 physical batches. Preserve earlier archives as comparison data.

## CAL v8 status

Start with [v8 results](../results/cal/v8/) and [verification instructions](../research/cal/v8/). The [equalized-firmware notebook](../results/cal/v8/Executed.ipynb) passed 360 physical batches. Replay the saved data with `python3 -B research/cal/v8/audit.py`. Preserve the original v6 measurements. The serial CPU and variable grant schedules were simulated only.

## Evidence map

| Study | Records | Hardware download |
|---|---|---|
| Equalized DMA return addresses, CAL v8 | [360 batches](../results/cal/v8/capture/) | [Three images](https://github.com/dragonlord1129/Unified-memory-architecture/releases/download/uma-cal-v8/KD240_Control_v8.zip) |
| Centered difference, CAL v6 and v7 | [360 batches](../results/cal/v6/) | [Three images](https://github.com/dragonlord1129/Unified-memory-architecture/releases/download/uma-cal-v7/KD240_Crossover_v6.zip) |
| CPU phases, CAL v5 | [840 batches](../results/cal/v5/) | [Four images](https://github.com/dragonlord1129/Unified-memory-architecture/releases/download/uma-cal-v7/KD240_Phase_v5.zip) |
| Refactored wrapper and counter control | [1,440 batches](../results/cal/revalidation/) | [Results notebook and overlays](https://github.com/dragonlord1129/Unified-memory-architecture/releases/download/uma-cal-v7/KD240_Notebook.zip) |
| Original resident workloads | [1,320 batches](../results/cal/kd240/) | [Eleven images](https://github.com/dragonlord1129/Unified-memory-architecture/releases/download/uma-cal-v7/KD240_CAL.zip) |
| Optical receiver | [Study](../fpga/pynq/study/) | [Optical and dual overlays](https://github.com/dragonlord1129/Unified-memory-architecture/releases/download/uma-cal-v7/KD240_Optical.zip) |

Each archive has its own firmware, expected values and measurement boundaries. Use matching bitstreams and hardware handoffs. Running a notebook replaces the active FPGA design. The [offline dashboard](kd240-results.html) displays the earlier refactored run. Open the downloaded HTML locally.

## Continuing the experiments

For the original board run, read the [v6 replay instructions](../research/cal/v6/README.md) first. The CPU and accelerator share single-port banks on the deployed images. The independent dual-port variant is an RTL experiment. The extra-cycle sensitivity sweep was exploratory. Avoid counting repeated batches as independent workloads. Preserve prediction locks and original trial files. Use separate output directories for new trials.

The [papers](../papers/) link each draft to its source archive. The current CAL draft uses the v6 evidence. Remaining questions include the calibration cost of exact timing versus ranking alone, recurrence under variable response latency, and generalization across processor implementations.

## Suggested starting prompt for a new session

Read README.md, docs/handoff.md, papers/README.md and research/cal/v8/README.md in this checkout. Inspect Git status and replay the existing offline checks before modifying measurement scripts. Distinguish simulation, timing reports, physical marker cycles and host wall time. Report any discrepancies, keep the original evidence intact, and continue from the latest verified results using the task I provide.
