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

## Demonstration

Each CPU program writes 16 words of A at 0x0000, 16 words of B at 0x0040, and a sentinel to each of the 16 output words at 0x0080. It starts the GPU, polls status, then loads and compares each output word. It repeats with different inputs and writes 1 (pass) or 0 (fail) to byte address 0x0100. The testbench observes the CPU transactions. The add and dot images perform lane-wise addition and multiplication respectively. The mul image performs a four-warp 4×4 matrix multiplication.

The three directed tests exercise CPU load dependencies and branch flushing under bus stalls, SRAM grant ordering and masked writes, and sparse GPU requests spanning two lines with delayed acceptance and completion.

## Read the addition waveform

Open the [captured trace](report/waveforms/add.vcd) locally with `gtkwave report/waveforms/add.vcd`. In the first launch, lane 3 adds 13 and 4. Output word 35 maps to bank 3, row 2, at CPU byte address `0x008C`. The GPU stores 17 at 1,905 ns. The CPU read is accepted at 2,265 ns and the response carries 17 at 2,275 ns. Sample the read data when the response is valid.

To reproduce the trace from the repository root:

```sh
mkdir -p build
iverilog -g2012 -s capture_add -o build/capture_add \
  report/waveforms/capture_add.sv rtl/cpu/*.v rtl/gpu/*.v rtl/*.sv tests/soc_tb.sv
vvp build/capture_add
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
