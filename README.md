# Unified Memory Architecture

The five-stage RV32I-subset pipeline in `rtl/cpu` and four-warp SIMT GPU in `rtl/gpu` share a single 16 KiB SRAM. The integration uses local copies of the Pipeline Core and GPU RTL. The SoC has one clock and an active-high reset. CPU and GPU instruction images are separate parameters on `uma_soc`. The default pair runs matrix addition.

## Follow a transaction

```mermaid
flowchart LR
    CPU["RV32I CPU"] -->|scalar requests| MAP["Address decode"]
    MAP -->|data access| RAM["Arbiter and 16 SRAM banks"]
    MAP -->|START| CTRL["Launch and status"]
    CTRL -->|run| GPU["4 warps × 16 lanes"]
    GPU -->|masked line requests| RAM
    RAM -->|line response| GPU
    GPU -->|finished| CTRL
    CTRL -->|status read| CPU
    RAM -->|scalar response| CPU
```

The CPU fetches, decodes, executes, accesses memory and writes back. The memory handshake can hold the pipeline while forwarding keeps pending results available. The GPU scheduler selects a warp and instruction. Its register file supplies lane operands, its SIMT ALU computes lane results or addresses, and its memory scheduler groups active lanes by line. Both processors fetch from private instruction ROMs. Sharing applies to physical data storage. Software establishes buffer ownership by initializing before START and reading results after DONE.

| Explore | Entry point |
|---|---|
| Launch logic, status and bus routing | [SoC top](rtl/uma_soc.sv) |
| Pipeline stages, hazards and forwarding | [CPU top](rtl/cpu/pipeline_top.v) |
| Warp scheduling, arithmetic and load writeback | [GPU top](rtl/gpu/gpu_top.v) |
| Bank selection, arbitration and masked writes | [Shared SRAM](rtl/shared_sram.sv) |
| Every instance and pin, including generated GPU lanes | [Interactive RTL diagram](report/UMA%20RTL%20Signal%20Flow.html) · open the file locally after cloning |

## Run the design

From this directory, run `make test` with GNU Make and Icarus Verilog. Run `make add`, `make dot`, or `make mul` for a single workload. Run `make lint` with Verilator for the integrated RTL.

To change the CPU initialization values, edit the input vectors in `programs/build_demo.py`, run `make firmware` with Python 3, then run `make test`. The generated hex files contain instructions. Shared SRAM starts with unspecified contents and retains its contents across reset. Each CPU demo initializes every input and output word it uses with store instructions.

## Memory and launch

| CPU byte address | Function |
|---|---|
| 0x0000–0x3FFF | Shared data, aligned 32-bit CPU loads and stores |
| 0x4000 | Write 1 to start the preloaded GPU program while idle. A start while busy is ignored. Reads return zero. |
| 0x4004 | Status bit 0 is busy. Bit 1 is done and stays set until the next accepted launch or reset. Writes are ignored. |

GPU word index *w* corresponds to CPU byte address *4w*. GPU loads take the low 16 bits, and GPU stores zero-extend their 16-bit value to a full word. An invalid data address raises the sticky SoC fault output until reset. An invalid read returns zero and an invalid store has no effect.

Sixteen 256-word banks serve either one scalar CPU access or one aligned 16-word GPU line. The arbiter uses round-robin selection when both requesters are ready to issue. A request transfers on valid and ready. The requester receives a response after the clock edge that reads or writes the banks. The coalescer waits for each response and combines results across lines. A warp resumes when its final response has arrived and load writeback has occurred. Completion means all warps have halted.

The CPU MEM stage holds younger instructions during a pending access. A single accepted store commits once. A load response can forward directly to the next instruction in EX. A taken branch discards younger instructions. Polling GPU status orders the demo's output reads after GPU completion.

## Programs and outputs

Each target pairs a CPU instruction ROM with a GPU instruction ROM. The CPU writes 16 words of A starting at byte address `0x0000`, 16 words of B at `0x0040`, and 16 sentinel values (`0xFFFFFFFE`) into C at `0x0080`. It writes START, polls STATUS until DONE, then reads and compares all 16 outputs. It repeats with fresh inputs before writing its final signature to `0x0100`. A signature of 1 means both launches passed. A mismatch branches to firmware that writes 0. [CPU firmware generator](programs/build_demo.py) · [System testbench](tests/soc_tb.sv)

| Command | CPU / GPU instruction images | What the GPU computes | Worked output from launch 1 |
|---|---|---|---|
| `make add` | [CPU](programs/cpu_add.hex) / [GPU](programs/gpu_add.hex) | Adds corresponding 16-bit elements. Addition firmware sets A[0] to −1 to exercise wraparound. | C[0] = (0xFFFF + 1) mod 65536 = 0. C[3] = 13 + 4 = **17**. |
| `make dot` | [CPU](programs/cpu_dot.hex) / [GPU](programs/gpu_dot.hex) | Multiplies corresponding elements and stores all 16 products. There is no sum reduction. | C[3] = 13 × 4 = **52**. |
| `make mul` | [CPU](programs/cpu_mul.hex) / [GPU](programs/gpu_mul.hex) | Multiplies two row-major 4 × 4 matrices. Each output sums four products from a row of A and a column of B. | C[0,3] = 10×4 + 11×3 + 12×2 + 13×1 = **110**. |

For launch number `r` (1 or 2), the shipped firmware uses `A[i] = 10*r + i` and `B[i] = r + (i % 5)`, with the A[0] override for addition. For all three programs, the fourth output word is at CPU byte address `0x008C`. Reading that same address in the first launch gives **17**, **52**, or **110** depending on the GPU image.

<details>
<summary>All CPU readbacks from both launches (decimal, in address order)</summary>

A new line begins every four consecutive words. For matrix multiplication each line is a matrix row.

**add**

```text
Launch 1                 Launch 2
  0  13  15  17            1  24  26  28
 19  16  18  20           30  27  29  31
 22  24  21  23           33  35  32  34
 25  27  29  26           36  38  40  37
```

**dot**

```text
Launch 1                 Launch 2
 10  22  36  52           40  63  88 115
 70  15  32  51          144  50  78 108
 72  95  20  42          140 174  60  93
 66  92 120  25          128 165 204  70
```

**mul**

```text
Launch 1                 Launch 2
152 143 129 110          368 349 325 296
204 191 173 150          436 413 385 352
256 239 217 190          504 477 445 408
308 287 261 230          572 541 505 464
```

</details>

The simulator prints a summary after the CPU writes its pass signature. For example, `make add` prints:

```text
PASS programs/gpu_add.hex: two launches, 96 CPU initialization stores, 32 verified results
```

The counts come from 48 initialization stores (16 each for A, B and C) and 16 verified loads per launch. The other targets print the same counts with their respective GPU image names.

## Read the simulated waveforms

These figures show the first launch of each shipped program. At a rising clock edge, `gpu_fire` marks an accepted line request. If `line_write` is high at that edge, SRAM accepts a store. The dashed markers identify those edges. `line_rsp` acknowledges the transaction. The figures use nanoseconds; the raw VCD files use a 1 ps timescale.

### Addition

![Addition waveform showing lane 3 store data of 17 at the accepted write edge at 1905 ns](report/waveforms/add-store.png)

At **1,905 ns**, the GPU stores the full C line with mask `0xFFFF`. The fourth word carries 17. In the full trace, the CPU requests that word at **2,265 ns** and receives 17 with `cpu_rsp` at **2,275 ns**. The response edge is where the CPU can use the value. [Full addition VCD](report/waveforms/add.vcd)

### Element-wise multiplication

![Element-wise multiplication waveform showing lane 3 store data of 52 at 1905 ns](report/waveforms/dot-store.png)

The first output store uses the same edge and mask as addition, but `lane3_store` carries **52**. Timing alone cannot distinguish the two computations here. The data bus and CPU readback reveal which operation ran. [Full element-wise multiplication VCD](report/waveforms/dot.vcd)

### Matrix multiplication

![Matrix multiplication waveform showing two accepted stores with different word masks](report/waveforms/mul-store.png)

At **3,005 ns** and **3,085 ns**, both stores target GPU line base word 32, the beginning of C. Their masks are hexadecimal **0001** and **0010**. The first enables word 0 of the line (C[0,0] = 152), and the second enables word 4 (C[1,0] = 204). The remaining words retain their previous contents at each write. [Full matrix multiplication VCD](report/waveforms/mul.vcd)

To reproduce a capture from the repository root, set `k` to `add`, `dot`, or `mul`. The command writes the selected VCD and records the values sampled at each rising edge in a text log.

```sh
k=add
mkdir -p build
iverilog -g2012 -s capture_add -o "build/capture_$k" \
  "-Pcapture_add.CPU_IMAGE=\"programs/cpu_${k}.hex\"" \
  "-Pcapture_add.GPU_IMAGE=\"programs/gpu_${k}.hex\"" \
  "-Pcapture_add.VCD_FILE=\"report/waveforms/${k}.vcd\"" \
  report/waveforms/capture_add.sv rtl/cpu/*.v rtl/gpu/*.v rtl/*.sv tests/soc_tb.sv
vvp "build/capture_$k" > "build/capture_$k.log"
gtkwave "report/waveforms/${k}.vcd"
```

## FPGA synthesis and routed timing

Run `make fpga` with Vivado on PATH. On this machine use `make fpga VIVADO=/home/dragonlord/2025.2/Vivado/bin/vivado`. Set `PART` and `CLOCK_MHZ` to override the reference device and clock. The flow builds the default addition firmware, writes synthesis and routed checkpoints under `build/fpga`, and checks internal setup and hold slack.

Vivado 2025.2 fully routed 16,926 nets on the XC7Z020-CLG400-1 at 50 MHz. Worst setup slack was +0.838 ns and worst hold slack was +0.020 ns. The design used 11,405 LUTs, 6,749 registers, and 16 RAMB18E1 primitives. The longest setup path was inside the GPU memory scheduler, from the queue pointer to the write-enable logic for store line data.

These results cover the internal clock domain with the default ROM images. The five external ports still require board pin locations and I/O standards, plus board-specific interface timing for reset and status. Vivado also flags asynchronously reset CPU registers driving block RAM controls (REQP-1840), which leaves memory behavior during asynchronous reset assertion outside the timing result, and the standalone programmable-logic design triggers the Zynq PS7 integration warning. See `build/fpga/drc.rpt` before using the design on hardware.

### K24 device targeted by the KD240 kit

The default addition design also routed on `xck24-ubva530-2LV-c` in Vivado 2025.2. At 50 MHz all 16,300 routable nets completed, with +9.000 ns worst internal setup slack and +0.011 ns worst hold slack. The implementation used 11,844 CLB LUTs, 6,774 registers, 16 RAMB18E2 blocks and zero DSPs. Reproduce it with `make fpga PART=xck24-ubva530-2LV-c CLOCK_MHZ=50`. This writes to the same build directory as the reference target.

Execution on a physical KD240 is unverified. The standalone top has five ports with outstanding pin-location and I/O-standard checks. Board bring-up requires a clock and reset connection, a constrained wrapper, and observation of the CPU pass signature after programming.

## Whole-system UVM regression

Run `make verify XSIM_BIN=/home/dragonlord/2025.2/Vivado/bin` on this machine. This runs Verilator lint, the six Icarus tests and the XSim UVM 1.2 regression. With Vivado tools on PATH, use `make verify`. For UVM alone use `make uvm`. Set `UVM_SEED` to reproduce a different pair of input matrices per kernel (default 1729). Logs are written under `build/uvm/`.

The UVM test drives reset. CPU firmware supplies the memory and launch traffic. A passive monitor observes accepted CPU word and GPU line transactions, responses, and status. The scoreboard reconstructs SRAM contents from writes, computes expected results from the CPU's observed input buffers, and compares the GPU's masked stores and the CPU's subsequent loads. It also checks response ownership, launch and completion order, busy polling, and a fresh set of 48 initialization stores before each launch.

Each kernel runs once with its shipped firmware and once with seeded inputs. Each case interrupts the first launch during a GPU read, reboots the CPU, and checks two completed launches. Matrix multiplication must also exercise simultaneous CPU and GPU requests. A separate negative control pairs the addition CPU program with the element-wise multiplication GPU image. The regression requires the scoreboard to identify the incorrect GPU store before the firmware reports its result.

The verification scope is the three supplied workloads and the documented directed corner cases. The reset scenario exercises RTL simulation. Electrical reset behavior, board I/O, and physical FPGA execution remain board-level validation items.

## Results and research directions

Six positive UVM cases checked 192 output words across twelve completed launches. The negative control detected a mismatched kernel. These results establish correctness for the exercised workloads. Memory contention, access pattern and warp scheduling can all affect latency.

- **Arithmetic coverage.** Add directed signed comparison and high-product tests and address the corner cases before extending ISA correctness claims.
- **Lane mapping.** Compare the shipped matrix multiply with a mapping that assigns distinct output cells to lanes. Hold inputs, clock and SRAM capacity constant.
- **Cost of sharing.** Compare against equal-capacity private memories and include input and output copy time. Record launch-to-result cycles, CPU wait cycles, useful words per granted line, and FPGA area.
- **Hardware evidence.** Capture accepted START, GPU writes, DONE and the CPU signature on the KD240. Archive firmware, tool version, clock constraints and waveform alongside measurements.
