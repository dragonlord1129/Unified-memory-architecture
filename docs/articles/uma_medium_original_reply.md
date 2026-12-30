I'll write this as a complete technical article for Medium, starting with the fundamental motivation and gradually moving toward the RTL implementation, FPGA realization, mathematical model, verification, and experimental results.

All diagrams and graphs use **Mermaid**, so you can render them in the [Mermaid Live Editor](https://mermaid.live/) and redraw them in your preferred illustration software.

I have included the experimental results supporting our IEEE CAL research, including the limitations and negative results. The manuscript itself remains private.

---

# Building a Unified Memory Architecture for a Custom RISC-V CPU and SIMT GPU on FPGA

### From Verilog implementation to physical hardware validation on the AMD Kria KD240

**Bibhav Jha, Saurab Poudel, Prabhat Chaulagain, Prachun Shrestha and Surendra Shrestha**

---

# Abstract

Modern computing systems increasingly rely on heterogeneous architectures that combine general-purpose processors with specialized accelerators. Although accelerators offer considerable computational parallelism, the movement of data between processors and accelerators can introduce significant performance overhead.

This project investigates the design and implementation of a Unified Memory Architecture (UMA) integrating a custom five-stage pipelined RISC-V processor and a 16-lane Single Instruction Multiple Thread (SIMT) GPU. Both processors communicate through a shared, banked on-chip SRAM subsystem.

The architecture is developed using Verilog and SystemVerilog and evaluated against alternative memory organizations, including separate CPU and GPU memories connected through serial and overlapping Direct Memory Access (DMA) engines.

The investigation extends beyond functional implementation to examine memory contention, bank-level parallelism, computational reuse, transfer overhead, arbitration policies, and the conditions under which private accelerator memory becomes preferable to shared memory.

The proposed architectures were evaluated through 7,928 RTL simulations in the dependent-workload study, implemented using AMD Vivado 2025.2, and physically validated on the AMD Kria KD240 development board using PYNQ.

Eleven FPGA configurations achieved timing closure at 100 MHz. Physical experiments comprising 1,320 measurement batches verified 675,840 output words without mismatches. A launch-interval-based performance model reproduced ten selected hardware timing predictions with zero cycle error.

The results demonstrate that the effectiveness of shared memory depends significantly on workload characteristics, memory arbitration, concurrent processor activity, and data reuse. They also demonstrate that improvements in accelerator execution time do not necessarily translate into equivalent application-level improvements.

---

# 1. Introduction

## 1.1 Why did we build this architecture?

A CPU and a GPU approach computation differently.

A CPU is designed to execute complex sequences of instructions, make decisions, handle branches, manage dependencies, and coordinate system activities.

A GPU is designed to perform similar operations across multiple data elements simultaneously.

Consider the addition of two arrays containing sixteen elements.

```text
A = [1, 2, 3, 4, ..., 16]

B = [2, 4, 6, 8, ..., 32]

C = A + B
```

A simple scalar processor might execute the following loop.

```c
for (int i = 0; i < 16; i++) {
    C[i] = A[i] + B[i];
}
```

Each iteration requires loading operands, performing addition, storing the result, and managing loop control.

A sixteen-lane GPU can assign one element to each computational lane.

```mermaid
flowchart TB
    A["Input Array A"] --> GPU
    B["Input Array B"] --> GPU

    subgraph GPU["16-Lane Parallel Execution"]
        direction LR
        L0["Lane 0<br/>A0 + B0"]
        L1["Lane 1<br/>A1 + B1"]
        L2["Lane 2<br/>A2 + B2"]
        L3["..."]
        L15["Lane 15<br/>A15 + B15"]
    end

    GPU --> C["Output Array C"]

    style GPU fill:#dbeafe,stroke:#2563eb
    style C fill:#dcfce7,stroke:#16a34a
```

**Figure 1.** Data-parallel execution using sixteen computational lanes.

Ideally, sixteen additions can be performed by a single parallel arithmetic instruction.

However, the complete computation also involves instruction fetching, memory accesses, synchronization, scheduling, and result collection.

This introduces an important architectural question.

**What happens when moving the data to the GPU takes longer than performing the computation itself?**

That question became the foundation of our project.

---

# 2. Problem statement

## 2.1 The conventional discrete-memory architecture

In a conventional discrete-memory system, the CPU and GPU maintain separate memories.

The CPU prepares the input data in its own memory. The data must then be transferred into accelerator memory before the GPU can process it.

After computation, the output must be transferred back.

```mermaid
flowchart LR
    CPU["CPU"] <--> HM["CPU Memory"]

    HM <-->|"Data transfer"| DMA["DMA Controller"]

    DMA <-->|"Data transfer"| GM["GPU Memory"]

    GM <--> GPU["GPU"]

    style CPU fill:#dbeafe,stroke:#2563eb
    style GPU fill:#dcfce7,stroke:#16a34a
    style DMA fill:#fee2e2,stroke:#dc2626
    style HM fill:#fef3c7,stroke:#d97706
    style GM fill:#fef3c7,stroke:#d97706
```

**Figure 2.** Separate CPU and GPU memories connected through a DMA controller.

The execution sequence is straightforward.

```mermaid
sequenceDiagram
    participant CPU
    participant HM as CPU Memory
    participant DMA
    participant GM as GPU Memory
    participant GPU

    CPU->>HM: Initialize input data
    CPU->>DMA: Request upload
    DMA->>HM: Read input
    DMA->>GM: Write input
    DMA-->>CPU: Upload complete

    CPU->>GPU: Start execution
    GPU->>GM: Read operands
    GPU->>GPU: Compute
    GPU->>GM: Store results
    GPU-->>CPU: Execution complete

    CPU->>DMA: Request download
    DMA->>GM: Read results
    DMA->>HM: Write results
    DMA-->>CPU: Download complete
    CPU->>HM: Verify results
```

**Figure 3.** Execution workflow of a separate-memory accelerator.

The total execution time for a simplified serial implementation can be expressed as

\[
T_{\mathrm{DMA}} =
T_{\mathrm{setup}}+
T_{\mathrm{upload}}+
T_{\mathrm{compute}}+
T_{\mathrm{download}}+
T_{\mathrm{sync}}
\]

For computationally intensive applications, the transfer cost may represent a small fraction of execution time.

For short computational kernels, it can dominate the entire operation.

---

## 2.2 The proposed Unified Memory Architecture

Our initial solution was to provide both processors access to the same physical data memory.

```mermaid
flowchart TB
    CPU["RISC-V CPU"]
    GPU["SIMT GPU"]

    CPU <-->|"Scalar requests"| ARB["Memory Arbiter"]
    GPU <-->|"Parallel requests"| ARB

    ARB <--> SRAM["16 KiB Shared SRAM"]

    style CPU fill:#dbeafe,stroke:#2563eb
    style GPU fill:#dcfce7,stroke:#16a34a
    style ARB fill:#fef3c7,stroke:#d97706
    style SRAM fill:#ede9fe,stroke:#7c3aed
```

**Figure 4.** Proposed shared-memory organization.

The CPU writes the input data into shared SRAM.

The GPU reads those same memory locations, performs its computation, and writes the results back into shared SRAM.

The CPU subsequently reads the results directly.

There is no explicit CPU-to-GPU input copy or GPU-to-CPU result copy.

The simplified execution time becomes

\[
T_{\mathrm{UMA}} =
T_{\mathrm{setup}}+
T_{\mathrm{compute}}+
T_{\mathrm{contention}}+
T_{\mathrm{sync}}
\]

The transfer overhead has been eliminated from this execution path.

However, we have introduced another problem.

### Memory contention

What happens when the CPU and GPU request access to memory simultaneously?

If both processors require the same physical memory resource, one processor must wait.

This creates a trade-off.

| Shared memory | Separate memory |
|---|---|
| Eliminates explicit data copies | Requires data transfers |
| Flexible shared capacity | Dedicated memory capacity |
| Potential CPU–GPU contention | Independent memory access after transfer |
| Simple data sharing | More complicated data management |
| Sensitive to arbitration policy | Sensitive to DMA scheduling |
| Can benefit short workloads | Can benefit repeated computation |

This observation led us toward a more substantial research problem.

## 2.3 The research questions

Our investigation ultimately focused on five questions.

1. How much execution time can shared memory save compared with separate memory and DMA?
2. How significantly does memory arbitration affect performance?
3. Can overlapping DMA transfers with GPU computation eliminate the advantage of UMA?
4. At what number of repeated GPU launches does separate memory become faster?
5. Can this crossover be predicted without simulating every possible workload length?

---

# 3. Overall system architecture

The architecture was developed by integrating two previously independent processor designs.

- A custom five-stage pipelined RISC-V CPU.
- A custom four-warp, sixteen-lane SIMT GPU.

A shared memory subsystem, launch controller, address decoder, and synchronization mechanism were subsequently developed to connect them.

## 3.1 Complete architectural block diagram

```mermaid
flowchart TB

    CLK["System Clock and Reset"]

    subgraph CPU_SYSTEM["RISC-V CPU"]
        CIM["CPU Instruction Memory"]
        IF["Instruction Fetch"]
        ID["Instruction Decode"]
        EX["Execute"]
        MEM["Memory Access"]
        WB["Write Back"]
        HZ["Hazard and Forwarding Unit"]

        CIM --> IF
        IF --> ID
        ID --> EX
        EX --> MEM
        MEM --> WB
        WB --> ID

        HZ -.-> IF
        HZ -.-> ID
        HZ -.-> EX
    end

    subgraph CONTROL["System Control"]
        DEC["Address Decoder"]
        START["GPU Launch Controller"]
        STATUS["BUSY and DONE Registers"]
    end

    subgraph GPU_SYSTEM["SIMT GPU"]
        WS["Warp Scheduler"]
        GIM["GPU Instruction Memory"]
        GD["Instruction Decoder"]
        RF["SIMT Register File"]
        ALU["16 Parallel ALUs"]
        MS["Memory Scheduler and Coalescer"]

        WS --> GIM
        GIM --> GD
        GD --> RF
        RF --> ALU
        ALU --> MS
        MS --> RF
        MS -.-> WS
    end

    subgraph MEMORY["Unified Memory Subsystem"]
        ARB["Bank-Aware Arbiter"]
        SRAM["16 Banks of Shared SRAM"]
        ARB <--> SRAM
    end

    MEM <--> DEC
    DEC --> START
    START --> WS
    WS --> STATUS
    STATUS --> DEC

    DEC <-->|"CPU requests"| ARB
    MS <-->|"GPU requests"| ARB

    CLK -.-> CPU_SYSTEM
    CLK -.-> GPU_SYSTEM
    CLK -.-> MEMORY

    style CPU_SYSTEM fill:#dbeafe,stroke:#2563eb
    style GPU_SYSTEM fill:#dcfce7,stroke:#16a34a
    style MEMORY fill:#ede9fe,stroke:#7c3aed
    style CONTROL fill:#fef3c7,stroke:#d97706
```

**Figure 5.** Overall architecture of the integrated RISC-V CPU–SIMT GPU system.

## 3.2 Architectural specifications

| Parameter | Implementation |
|---|---|
| CPU architecture | RV32I subset |
| CPU data width | 32 bits |
| CPU pipeline depth | 5 stages |
| GPU architecture | Custom SIMT |
| GPU arithmetic width | 16 bits |
| GPU computational lanes | 16 |
| Number of warps | 4 |
| Logical thread contexts | 64 |
| GPU registers per thread | 16 |
| Shared data memory | 16 KiB |
| SRAM banks | 16 |
| Words per bank | 256 |
| Memory word width | 32 bits |
| GPU memory line | 16 words |
| GPU memory line width | 512 bits |
| CPU instruction memory | Separate |
| GPU instruction memory | Separate |
| Target frequency | 100 MHz |
| FPGA platform | AMD Kria KD240 |
| Implementation tool | Vivado 2025.2 |
| Hardware interface | AXI4-Lite |
| Host environment | PYNQ 3.0.1 |

An important distinction is that our UMA shares **data memory**. The processors retain independent instruction memories and instruction sets.

Our design also operates without a cache hierarchy or virtual memory. It is an explicitly managed, shared on-chip SRAM architecture.

---

# 4. The RISC-V CPU

The CPU acts as the main controller of the system.

Its responsibilities include

- Preparing input data.
- Initializing memory.
- Launching GPU programs.
- Executing concurrent CPU workloads.
- Monitoring GPU completion.
- Collecting and verifying results.

## 4.1 Five-stage pipeline

The CPU implements a conventional five-stage pipeline.

```mermaid
flowchart LR

    IF["IF<br/>Instruction Fetch"]
    R1["IF / ID"]
    ID["ID<br/>Instruction Decode"]
    R2["ID / EX"]
    EX["EX<br/>Execution"]
    R3["EX / MEM"]
    MEM["MEM<br/>Memory Access"]
    R4["MEM / WB"]
    WB["WB<br/>Write Back"]

    IF --> R1 --> ID --> R2 --> EX --> R3 --> MEM --> R4 --> WB

    WB -.->|"Register update"| ID
    MEM -.->|"Forwarding"| EX
    WB -.->|"Forwarding"| EX

    style IF fill:#dbeafe
    style ID fill:#dcfce7
    style EX fill:#fef3c7
    style MEM fill:#ede9fe
    style WB fill:#fee2e2
```

**Figure 6.** Five-stage pipelined CPU with forwarding paths.

### Stage 1 — Instruction Fetch

The Program Counter identifies the address of the instruction being executed.

The instruction memory returns a 32-bit instruction.

During normal sequential execution,

\[
PC_{\mathrm{next}}=PC+4
\]

A branch or jump may select a different address.

### Stage 2 — Instruction Decode

The instruction is separated into its constituent fields.

These include the opcode, source registers, destination register, immediate value and function fields.

The control unit determines what operation the processor must perform.

### Stage 3 — Execute

The Arithmetic Logic Unit performs operations such as addition, subtraction and logical operations.

This stage also calculates memory addresses and branch targets.

For example,

```assembly
lw x5, 16(x2)
```

requires the effective address

\[
Address=R[x2]+16
\]

### Stage 4 — Memory Access

The CPU sends load and store requests to the memory subsystem.

This stage required significant modification during integration.

The original processor could access its local memory directly. With unified memory, a request may need to wait because the GPU is using the required memory resources.

Consequently, the pipeline must support variable memory-access latency.

### Stage 5 — Write Back

The final result is written into the destination register.

The result may originate from the ALU or a completed memory read.

---

## 4.2 Pipeline execution

Consider four independent instructions.

```assembly
add x1, x2, x3
sub x4, x5, x6
and x7, x8, x9
or  x10, x11, x12
```

Their ideal pipeline execution appears as follows.

| Instruction | C1 | C2 | C3 | C4 | C5 | C6 | C7 | C8 |
|---|---|---|---|---|---|---|---|---|
| ADD | IF | ID | EX | MEM | WB | | | |
| SUB | | IF | ID | EX | MEM | WB | | |
| AND | | | IF | ID | EX | MEM | WB | |
| OR | | | | IF | ID | EX | MEM | WB |

The pipeline allows multiple instructions to occupy different stages simultaneously.

Real execution may include stalls caused by dependencies, branches and unavailable memory resources.

## 4.3 CPU module summary

| Verilog module | Responsibility |
|---|---|
| `pipeline_top` | Integrates the CPU pipeline and external memory interface |
| `fetch_cycle` | Controls instruction fetching and PC updates |
| `PC` | Stores the current program counter |
| `pc_adder` | Calculates the sequential instruction address |
| `cpu_instruction_memory` | Stores the CPU firmware |
| `decode_cycle` | Reads registers and decodes instructions |
| `registerFile` | Stores architectural register values |
| `control_unit` | Generates CPU control signals |
| `cpu_main_decoder` | Determines instruction-level control operations |
| `alu_decoder` | Selects the required ALU function |
| `sign_extend` | Expands immediate values to 32 bits |
| `execute_cycle` | Performs arithmetic, address calculation and branch evaluation |
| `cpu_alu` | Implements CPU arithmetic and logical operations |
| `hazard_unit` | Detects dependencies and generates forwarding, stall and flush controls |
| `memory_cycle` | Manages memory-stage execution |
| `writeback_cycle` | Selects the value written to the register file |
| `mux` | Selects between two data inputs |
| `mux_3_by_1` | Selects between three data inputs, including forwarding sources |

---

# 5. The SIMT GPU

The GPU is responsible for parallel computation.

Unlike the CPU, which executes a scalar instruction stream, our GPU executes instructions across multiple lanes.

## 5.1 Understanding SIMT

SIMT stands for Single Instruction Multiple Thread.

Consider the following instruction.

```text
ADD R3, R1, R2
```

Each active lane executes the same instruction using its own register values.

```mermaid
flowchart TB

    INS["Single ADD Instruction"]

    INS --> DEC["GPU Instruction Decoder"]

    DEC --> L0
    DEC --> L1
    DEC --> L2
    DEC --> LN
    DEC --> L15

    subgraph PAR["Parallel Execution"]
        L0["Lane 0<br/>1 + 10"]
        L1["Lane 1<br/>2 + 20"]
        L2["Lane 2<br/>3 + 30"]
        LN["..."]
        L15["Lane 15<br/>16 + 160"]
    end

    L0 --> O0["11"]
    L1 --> O1["22"]
    L2 --> O2["33"]
    LN --> ON["..."]
    L15 --> O15["176"]

    style PAR fill:#dcfce7,stroke:#16a34a
```

**Figure 7.** A single instruction operating on independent lane data.

The sixteen active lanes can perform sixteen arithmetic operations during one parallel arithmetic issue.

At 100 MHz, the ideal upper bound for a single-operation-per-lane instruction stream is

\[
16\times100\times10^6
\]

\[
=1.6\times10^9
\]

or 1.6 billion lane operations per second.

Actual throughput is lower because memory instructions, control operations, stalls, inactive lanes and scheduling consume cycles.

---

## 5.2 Warp organization

Our GPU contains four warps.

Each warp represents sixteen logical thread contexts.

```mermaid
flowchart TB

    WS["Warp Scheduler"]

    WS --> W0["Warp 0<br/>Threads 0–15"]
    WS --> W1["Warp 1<br/>Threads 16–31"]
    WS --> W2["Warp 2<br/>Threads 32–47"]
    WS --> W3["Warp 3<br/>Threads 48–63"]

    W0 --> SELECT["Selected Warp"]
    W1 --> SELECT
    W2 --> SELECT
    W3 --> SELECT

    SELECT --> EXEC["16 Physical Execution Lanes"]

    EXEC --> RESULT["Register or Memory Writeback"]

    style WS fill:#fef3c7
    style EXEC fill:#dcfce7
```

**Figure 8.** Four logical warps sharing sixteen physical computation lanes.

The GPU supports 64 logical thread contexts.

Only sixteen computational lanes are physically instantiated.

The warp scheduler maintains execution state for each warp, including

- Program counter.
- Active lane mask.
- Memory stall status.
- Completion status.

When an eligible warp encounters a memory operation, the scheduler can select another available warp, subject to shared scheduling and memory resources.

This helps utilize computational resources while memory operations are outstanding.

---

## 5.3 GPU execution workflow

```mermaid
flowchart TD

    A["Select Ready Warp"]
    B["Fetch GPU Instruction"]
    C["Decode Instruction"]
    D["Read Lane Registers"]
    E{"Instruction Type"}

    F["Parallel ALU Execution"]
    G["Memory Scheduler"]
    H["Branch or Jump"]
    I["Mark Warp Finished"]

    J["Register Writeback"]
    K["Update Warp State"]
    L{"All Warps Finished?"}
    M["Assert GPU DONE"]

    A --> B --> C --> D --> E

    E -->|"Arithmetic"| F
    E -->|"Load or Store"| G
    E -->|"Control Flow"| H
    E -->|"HALT"| I

    F --> J
    G -->|"Load response"| J
    G -->|"Store complete"| K

    J --> K
    H --> K
    I --> K

    K --> L
    L -->|"No"| A
    L -->|"Yes"| M

    style E fill:#fef3c7
    style M fill:#dcfce7
```

**Figure 9.** Simplified GPU instruction execution flow.

---

## 5.4 GPU module summary

| Verilog module | Responsibility |
|---|---|
| `gpu_top` | Integrates the complete GPU |
| `warp_scheduler` | Maintains warp execution states and selects executable warps |
| `gpu_instruction_memory` | Stores GPU instructions |
| `instruction_decoder` | Extracts opcode, register addresses and immediate fields |
| `gpu_main_decoder` | Generates GPU execution and memory controls |
| `imm_gen` | Formats immediate operands |
| `reg_file_simt` | Stores per-warp and per-lane register values |
| `simt_alu` | Instantiates and coordinates parallel arithmetic lanes |
| `gpu_lane_isa` | Implements the optimized arithmetic operations used by the integrated GPU |
| `gpu_alu` | Provides the more general standalone arithmetic implementation |
| `booth_multiplier` | Implements Booth-based multiplication in the standalone ALU |
| `non_restoring_divider_comb` | Implements combinational division in the standalone ALU |
| `memory_scheduler` | Collects, groups and completes GPU memory requests |

---

## 5.5 Optimizing the GPU arithmetic unit

One of our most important implementation discoveries occurred during FPGA timing analysis.

The original general-purpose GPU arithmetic unit included a combinational divider.

A combinational divider creates a long chain of dependent logic.

Replicating that logic across multiple lanes introduced substantial timing and resource pressure.

However, examination of the active GPU instruction decoder showed that the integrated GPU programs required only the following arithmetic functions.

| Operation | Function |
|---|---|
| ADD | Addition |
| SUB | Subtraction |
| AND | Bitwise AND |
| OR | Bitwise OR |
| XOR | Bitwise XOR |
| MUL | Low 16-bit multiplication result |

We therefore implemented a dedicated arithmetic module called `gpu_lane_isa`.

```mermaid
flowchart TB

    subgraph ORIGINAL["Original General-Purpose Lane"]
        A1["Operands"] --> A2["Adder and Subtractor"]
        A1 --> A3["Logical Operations"]
        A1 --> A4["Booth Multiplier"]
        A1 --> A5["Combinational Divider"]

        A2 --> A6["Result Multiplexer"]
        A3 --> A6
        A4 --> A6
        A5 --> A6
    end

    subgraph OPT["Optimized Integrated Lane"]
        B1["Operands"] --> B2["Adder and Subtractor"]
        B1 --> B3["Logical Operations"]
        B1 --> B4["DSP-Oriented Multiplier"]

        B2 --> B5["Result Multiplexer"]
        B3 --> B5
        B4 --> B5
    end

    ORIGINAL --> OPT

    style ORIGINAL fill:#fee2e2,stroke:#dc2626
    style OPT fill:#dcfce7,stroke:#16a34a
```

**Figure 10.** Simplification of the active GPU arithmetic path.

The general-purpose ALU remains available in the source repository.

The integrated GPU selects the optimized implementation through a configuration parameter.

This optimization helped enable operation at 100 MHz while preserving the operations required by the active instruction set.

---

# 6. Unified memory subsystem

The memory subsystem is the central architectural contribution of this project.

## 6.1 Physical memory organization

Our shared SRAM contains 4,096 words.

Each word is 32 bits wide.

\[
4096\times32=131072\text{ bits}
\]

\[
\frac{131072}{8}=16384\text{ bytes}
\]

Therefore,

\[
\boxed{\text{Total memory}=16\text{ KiB}}
\]

The memory is divided into sixteen independent banks.

Each bank contains 256 words.

```mermaid
flowchart TB

    ARB["Memory Arbiter"]

    ARB --> B0["Bank 0<br/>256 × 32"]
    ARB --> B1["Bank 1<br/>256 × 32"]
    ARB --> B2["Bank 2<br/>256 × 32"]
    ARB --> B3["Bank 3<br/>256 × 32"]
    ARB --> BX["..."]
    ARB --> B15["Bank 15<br/>256 × 32"]

    B0 --> OUT["Memory Response Network"]
    B1 --> OUT
    B2 --> OUT
    B3 --> OUT
    BX --> OUT
    B15 --> OUT

    style ARB fill:#fef3c7
    style OUT fill:#ede9fe
```

**Figure 11.** Sixteen-bank SRAM organization.

The advantage of banking is that the GPU can access multiple independent words using one aligned line request.

A complete GPU memory line contains

\[
16\times32=512\text{ bits}
\]

or 64 bytes.

---

## 6.2 CPU and GPU addressing

The CPU and GPU use different addressing conventions.

The RISC-V CPU uses byte addresses.

The GPU memory interface uses word indices.

Consequently,

\[
GPU_{\text{word}}=
\frac{CPU_{\text{byte address}}}{4}
\]

For example,

| CPU byte address | GPU word index | Bank | Row |
|---|---:|---:|---:|
| 0x0000 | 0 | 0 | 0 |
| 0x0004 | 1 | 1 | 0 |
| 0x0008 | 2 | 2 | 0 |
| 0x003C | 15 | 15 | 0 |
| 0x0040 | 16 | 0 | 1 |
| 0x0044 | 17 | 1 | 1 |
| 0x008C | 35 | 3 | 2 |

The bank index is calculated using

\[
Bank=WordAddress\bmod16
\]

The row is calculated using

\[
Row=\left\lfloor\frac{WordAddress}{16}\right\rfloor
\]

These calculations can be implemented efficiently using bit selection.

```verilog
wire [3:0] bank_index = cpu_addr[5:2];
wire [7:0] row_index  = cpu_addr[13:6];
```

The two least significant bits represent the byte offset within a 32-bit word.

Because the CPU uses aligned word accesses, these two bits are zero for valid accesses.

```mermaid
flowchart LR

    A["CPU Byte Address"]

    A --> ROW["Bits 13–6<br/>Row Index"]
    A --> BANK["Bits 5–2<br/>Bank Index"]
    A --> OFFSET["Bits 1–0<br/>Byte Offset"]

    ROW --> SRAM["Selected SRAM Location"]
    BANK --> SRAM

    style ROW fill:#dbeafe
    style BANK fill:#dcfce7
    style OFFSET fill:#fef3c7
```

**Figure 12.** Shared SRAM address decomposition.

---

## 6.3 Memory coalescing

Suppose sixteen GPU lanes request sixteen consecutive memory locations.

```text
Lane 0  → Word 0
Lane 1  → Word 1
Lane 2  → Word 2
...
Lane 15 → Word 15
```

These addresses belong to the same aligned memory line.

The memory scheduler combines them into one line request.

```mermaid
flowchart TB

    L0["Lane 0<br/>Word 0"]
    L1["Lane 1<br/>Word 1"]
    L2["Lane 2<br/>Word 2"]
    LN["..."]
    L15["Lane 15<br/>Word 15"]

    L0 --> COAL
    L1 --> COAL
    L2 --> COAL
    LN --> COAL
    L15 --> COAL

    COAL["Memory Coalescer"]

    COAL --> REQ["One Aligned Line Request"]

    REQ --> SRAM["16 SRAM Banks"]

    SRAM --> RESP["512-bit Line Response"]

    RESP --> DIST["Distribute Data to Requested Lanes"]

    style COAL fill:#fef3c7
    style REQ fill:#dcfce7
```

**Figure 13.** Coalescing sixteen consecutive GPU accesses.

Now consider a different access pattern.

```text
Lane 0 → Word 2
Lane 1 → Word 5
Lane 2 → Word 18
Lane 3 → Word 20
```

The first two addresses belong to one memory line. The remaining two belong to another.

The coalescer must generate two line transactions and combine their responses.

```mermaid
flowchart LR

    A["Lane Requests<br/>2, 5, 18, 20"]

    A --> C["Coalescer"]

    C --> R1["Line 0<br/>Words 2 and 5"]
    C --> R2["Line 1<br/>Words 18 and 20"]

    R1 --> M["Merge Responses"]
    R2 --> M

    M --> WB["Lane Register Writeback"]
```

**Figure 14.** A non-contiguous access pattern spanning two memory lines.

This explains why memory access patterns significantly influence GPU performance.

The computational operation may remain identical while the number of required memory transactions changes.

---

# 7. Memory arbitration policies

## 7.1 Global arbitration

The simplest shared-memory design allows either the CPU or GPU to access memory during a grant opportunity.

When both processors request access, the arbiter uses a round-robin preference mechanism.

```mermaid
flowchart TD

    A["Memory Requests"]
    A --> B{"Memory Available?"}

    B -->|"No"| WAIT["Wait"]
    WAIT --> B

    B -->|"Yes"| C{"CPU and GPU Request?"}

    C -->|"CPU Only"| CPU["Grant CPU"]
    C -->|"GPU Only"| GPU["Grant GPU"]
    C -->|"Both"| RR["Round-Robin Selection"]

    RR --> CPU
    RR --> GPU

    CPU --> RESP["Memory Response"]
    GPU --> RESP

    RESP --> A
```

**Figure 15.** Global memory arbitration.

Global arbitration is straightforward, but it can unnecessarily serialize independent memory accesses.

Consider the following situation.

- The CPU requests bank 3.
- The GPU requests banks 0, 1 and 2.

These requests could physically occur together.

Global arbitration still grants access to only one requester.

---

## 7.2 Precise bank-aware arbitration

We improved the arbiter by examining the banks actually required by a GPU request.

Each GPU line request carries information about which word offsets are needed.

For example,

```text
Bank          15 ........ 7 6 5 4 3 2 1 0

GPU demand     0 ........ 0 0 0 0 0 1 1 1

CPU demand     0 ........ 0 0 0 0 1 0 0 0
```

The CPU requires bank 3.

The GPU requires banks 0, 1 and 2.

Their bank sets are disjoint.

Both can therefore receive access simultaneously.

```mermaid
flowchart TB

    CPU["CPU Request<br/>Bank 3"]
    GPU["GPU Request<br/>Banks 0, 1, 2"]

    CPU --> CHECK
    GPU --> CHECK

    CHECK{"Bank Conflict?"}

    CHECK -->|"No"| BOTH["Grant Both Requests"]
    CHECK -->|"Yes"| RR["Round-Robin Arbitration"]

    BOTH --> B0["Bank 0<br/>GPU"]
    BOTH --> B1["Bank 1<br/>GPU"]
    BOTH --> B2["Bank 2<br/>GPU"]
    BOTH --> B3["Bank 3<br/>CPU"]

    RR --> SINGLE["Grant One Request"]

    style BOTH fill:#dcfce7
    style RR fill:#fee2e2
```

**Figure 16.** Precise simultaneous access to disjoint memory banks.

A simplified representation of the RTL logic is

```verilog
wire [3:0] cpu_bank = cpu_addr[5:2];

wire conflict = gpu_demand[cpu_bank];

wire dual_grant =
    cpu_valid &&
    gpu_valid &&
    memory_available &&
    !conflict;
```

The actual implementation additionally checks memory bounds, alignment, request validity and response timing.

The most important improvement was supporting precise GPU read-demand masks as well as write masks.

### Arbitration comparison

| Property | Global UMA | Precise UMA |
|---|---|---|
| Simultaneous CPU–GPU grants | No | Yes, when disjoint |
| Bank-demand analysis | No | Yes |
| Read-demand masks | Conservative | Precise |
| Arbitration complexity | Lower | Higher |
| Potential memory concurrency | Lower | Higher |

Later hardware measurements showed that this modification can change which memory organization wins.

---

# 8. CPU–GPU communication and synchronization

The CPU communicates with the GPU through memory-mapped control registers.

## 8.1 Internal memory map

| Address | Purpose |
|---|---|
| `0x0000–0x3FFF` | 16 KiB shared data memory |
| `0x4000` | GPU START register |
| `0x4004` | GPU STATUS register |
| `0x4010–0x401C` | DMA control and status registers when enabled |

The dependent research firmware also uses a monitored memory location at `0x1FF0` for measurement markers.

## 8.2 GPU status register

The two least significant bits represent GPU state.

| Bit | Name | Description |
|---|---|---|
| 0 | BUSY | GPU execution is active |
| 1 | DONE | GPU execution has completed |

The relevant register values are

| Status | BUSY | DONE | Meaning |
|---|---:|---:|---|
| 0 | 0 | 0 | Idle after reset |
| 1 | 1 | 0 | Executing |
| 2 | 0 | 1 | Completed |

The DONE bit remains asserted until the next accepted launch or system reset.

This sticky behavior is important because the CPU may be performing another operation when the GPU finishes.

A single-cycle completion pulse could occur between two CPU status reads and go unnoticed.

## 8.3 GPU control state machine

```mermaid
stateDiagram-v2
    [*] --> Idle

    Idle --> Running: START accepted
    Running --> Running: Additional START ignored
    Running --> Completed: All warps halt

    Completed --> Running: New START accepted

    Idle --> Idle: Reset
    Running --> Idle: Reset
    Completed --> Idle: Reset

    state Idle {
        [*] --> Ready
        Ready: BUSY = 0
        Ready: DONE = 0
    }

    state Running {
        [*] --> Execute
        Execute: BUSY = 1
        Execute: DONE = 0
    }

    state Completed {
        [*] --> Finished
        Finished: BUSY = 0
        Finished: DONE = 1
    }
```

**Figure 17.** GPU launch and completion state machine.

---

# 9. Understanding a complete computation

Let us follow a single addition operation from CPU initialization to GPU execution and CPU verification.

## 9.1 Memory allocation

The original demonstration firmware uses three arrays.

| Array | Starting byte address | GPU word index |
|---|---|---:|
| A | `0x0000` | 0 |
| B | `0x0040` | 16 |
| C | `0x0080` | 32 |

Each array contains sixteen 32-bit memory words.

```mermaid
flowchart TB

    subgraph SRAM["Shared SRAM"]
        A["0x0000–0x003F<br/>Array A<br/>16 words"]
        B["0x0040–0x007F<br/>Array B<br/>16 words"]
        C["0x0080–0x00BF<br/>Array C<br/>16 words"]
        D["Remaining SRAM"]
    end

    CPU["CPU"] -->|"Initialize"| A
    CPU -->|"Initialize"| B
    CPU -->|"Write sentinel"| C

    A --> GPU["SIMT GPU"]
    B --> GPU

    GPU -->|"Store result"| C

    C -->|"Read and verify"| CPU

    style A fill:#dbeafe
    style B fill:#dbeafe
    style C fill:#dcfce7
```

**Figure 18.** Memory layout for the original sixteen-element addition demonstration.

## 9.2 Following the fourth element

Consider the following input values.

\[
A[3]=13
\]

\[
B[3]=4
\]

The expected result is

\[
C[3]=13+4=17
\]

The CPU initializes the two memory locations.

The CPU byte address of A[3] is

\[
0+3\times4=12
\]

The CPU byte address of B[3] is

\[
64+3\times4=76
\]

The CPU byte address of C[3] is

\[
128+3\times4=140
\]

The corresponding GPU word indices are

\[
A[3]=3,\quad B[3]=19,\quad C[3]=35
\]

All three map to bank 3, at successive rows.

```mermaid
sequenceDiagram
    participant CPU as RISC-V CPU
    participant RAM as Shared SRAM
    participant CTRL as Launch Controller
    participant GPU as SIMT GPU

    CPU->>RAM: Store 13 at byte address 12
    CPU->>RAM: Store 4 at byte address 76
    CPU->>RAM: Initialize output sentinel

    CPU->>CTRL: Write 1 to START
    CTRL->>GPU: Release GPU reset
    CTRL-->>CPU: BUSY = 1

    GPU->>RAM: Read word 3
    RAM-->>GPU: 13

    GPU->>RAM: Read word 19
    RAM-->>GPU: 4

    GPU->>GPU: Lane 3 computes 13 + 4

    GPU->>RAM: Store 17 at word 35

    GPU->>CTRL: All warps completed
    CTRL-->>CPU: DONE = 1

    CPU->>RAM: Read byte address 140
    RAM-->>CPU: 17

    CPU->>CPU: Compare against expected result
```

**Figure 19.** Complete life cycle of an addition result in the unified architecture.

The CPU and GPU access the same physical memory using different address representations.

No intermediate data transfer is required.

---

# 10. Developing alternative memory architectures

A meaningful evaluation requires more than demonstrating that shared memory works.

We needed to determine whether it performs better than realistic alternatives.

We developed several baseline architectures.

```mermaid
flowchart TB

    ROOT["Memory Architecture Evaluation"]

    ROOT --> CPU["CPU Only"]

    ROOT --> UMA["Unified Memory"]

    ROOT --> SPLIT["Separate Memory"]

    UMA --> G["Global Arbitration"]
    UMA --> P["Precise Bank Arbitration"]

    SPLIT --> COPY["CPU-Driven Copy"]
    SPLIT --> DMA["Hardware DMA"]

    DMA --> SER["Serial DMA"]
    DMA --> OVL["Overlapping DMA"]

    style UMA fill:#dcfce7
    style SPLIT fill:#dbeafe
    style P fill:#bbf7d0
    style OVL fill:#bfdbfe
```

**Figure 20.** Evolution of the evaluated memory architectures.

## 10.1 Separate memory with DMA

To maintain equal total data-memory capacity, the separate-memory architecture divides the 16 KiB SRAM into two regions.

- 8 KiB CPU memory.
- 8 KiB GPU memory.

```mermaid
flowchart LR

    CPU["RISC-V CPU"]
    HM["8 KiB Host SRAM"]

    DMA["Bidirectional DMA Engine"]

    GM["8 KiB Device SRAM"]
    GPU["SIMT GPU"]

    CPU <--> HM
    HM <--> DMA
    DMA <--> GM
    GM <--> GPU

    CPU -.->|"Configure transfers"| DMA
    CPU -.->|"Launch"| GPU

    style HM fill:#dbeafe
    style GM fill:#dcfce7
    style DMA fill:#fef3c7
```

**Figure 21.** Separate host and accelerator memories with hardware DMA.

The DMA engine autonomously transfers words between memories after being configured by the CPU.

## 10.2 DMA module workflow

```mermaid
flowchart TD

    A["Idle"]
    B["Receive DMA Configuration"]
    C{"Valid Transfer?"}
    D["Issue Source Read"]
    E["Wait for Read Response"]
    F["Buffer Data"]
    G["Issue Destination Write"]
    H["Advance Addresses and Counters"]
    I{"All Words Transferred?"}
    J["Signal Completion"]
    K["Signal Error"]

    A --> B --> C

    C -->|"Yes"| D
    C -->|"No"| K

    D --> E --> F --> G --> H --> I

    I -->|"No"| D
    I -->|"Yes"| J

    J --> A
    K --> A
```

**Figure 22.** Conceptual transfer workflow of the DMA engine. The RTL also manages buffered transfers and handshake backpressure.

## 10.3 Serial DMA

In serial DMA execution, the GPU waits for all required uploads to finish before computing.

The download begins after computation completes.

```mermaid
gantt
    title Serial DMA execution — illustrative schedule
    dateFormat X
    axisFormat %s

    section DMA
    Upload A       :a, 0, 3s
    Download A     :b, 8, 2s
    Upload B       :c, 10, 3s
    Download B     :d, 18, 2s

    section GPU
    Compute A      :e, 3, 5s
    Compute B      :f, 13, 5s
```

**Figure 23.** Serial DMA execution. Horizontal lengths are illustrative and do not represent measured seconds.

The disadvantage is that memory-transfer and computational hardware spend considerable time waiting for one another.

---

## 10.4 Overlapping DMA

To develop a stronger baseline, we implemented double buffering.

Two device-memory slots are reserved.

While the GPU operates on one slot, DMA can use the other slot for transfers.

```mermaid
flowchart TB

    CPU["CPU Controller"]

    CPU --> DMA["DMA Engine"]
    CPU --> GPU["SIMT GPU"]

    subgraph DEVICE["Device SRAM"]
        A["Buffer A<br/>Current Job"]
        B["Buffer B<br/>Next Job"]
    end

    GPU <-->|"Compute"| A
    DMA <-->|"Transfer"| B

    A -.->|"Exchange roles"| B

    style A fill:#dcfce7
    style B fill:#dbeafe
```

**Figure 24.** Double-buffered accelerator memory.

```mermaid
gantt
    title Overlapping DMA execution — illustrative schedule
    dateFormat X
    axisFormat %s

    section DMA
    Upload A        :a, 0, 3s
    Upload B        :b, 3, 3s
    Download A      :c, 8, 2s
    Download B      :d, 13, 2s

    section GPU
    Compute A       :e, 3, 5s
    Compute B       :f, 8, 5s
```

**Figure 25.** Overlapping communication and computation.

This approach substantially reduces exposed transfer overhead.

It also makes the comparison with unified memory much more meaningful.

---

# 11. Implementation methodology

The entire project was developed through several stages.

```mermaid
flowchart TD

    A["Architecture Definition"]
    B["Verilog and SystemVerilog RTL"]
    C["CPU and GPU Firmware Generation"]
    D["Functional Simulation"]
    E["RTL Verification"]
    F["Performance Benchmarking"]
    G["Vivado Synthesis"]
    H["Placement and Routing"]
    I["Timing and Resource Analysis"]
    J{"Timing Met?"}
    K["RTL Optimization"]
    L["AXI and Processing System Integration"]
    M["Final Implementation and Bitstream"]
    N["PYNQ Deployment"]
    O["Physical Hardware Verification"]
    P["Performance Analysis"]

    A --> B --> C --> D --> E --> F
    F --> G --> H --> I --> J

    J -->|"No"| K
    K --> B

    J -->|"Yes"| L
    L --> M --> N --> O --> P

    style E fill:#dbeafe
    style J fill:#fef3c7
    style O fill:#dcfce7
    style P fill:#ede9fe
```

**Figure 26.** Development and implementation methodology. The integrated AXI designs also undergo synthesis, routing and timing checks before bitstream generation.

---

# 12. Verilog and SystemVerilog implementation

## 12.1 Register Transfer Level design

The architecture was described at the Register Transfer Level, commonly called RTL.

At this abstraction level, we describe the hardware using registers, combinational operations, memory structures and clock-driven state transitions.

For example, the basic GPU launch mechanism can be represented through the following simplified RTL.

```verilog
always @(posedge clk) begin
    if (reset) begin
        busy <= 0;
        done <= 0;
    end
    else begin
        if (busy && gpu_finished) begin
            busy <= 0;
            done <= 1;
        end

        if (start_accepted && !busy) begin
            busy <= 1;
            done <= 0;
        end
    end
end
```

The registers retain their values between clock edges.

This hardware operates concurrently with other modules in the system.

The CPU pipeline, GPU scheduler, SRAM controller, DMA engine and monitoring counters are independent circuits connected through signals.

## 12.2 Memory handshake implementation

A valid-ready protocol is used to coordinate memory requests.

A transaction is accepted when

\[
Transfer=Valid\land Ready
\]

A simplified implementation is

```verilog
wire cpu_fire = cpu_valid && cpu_ready;
wire gpu_fire = gpu_valid && gpu_ready;
```

If a requester asserts valid while memory is unavailable, it must retain the request until acceptance.

```mermaid
sequenceDiagram
    participant CPU
    participant ARB as Memory Arbiter
    participant SRAM

    CPU->>ARB: VALID = 1
    ARB-->>CPU: READY = 0

    Note over CPU: Hold address and request

    CPU->>ARB: VALID remains asserted
    ARB-->>CPU: READY = 1

    ARB->>SRAM: Accept memory operation
    SRAM-->>ARB: Registered response
    ARB-->>CPU: Response valid

    Note over CPU: Resume execution
```

**Figure 27.** Memory transaction under backpressure.

The handshake prevents lost transactions and repeated stores when a processor stalls.

---

## 12.3 Firmware generation

Instead of manually writing thousands of machine-code instructions, Python scripts generate CPU and GPU firmware images.

```mermaid
flowchart LR

    W["Workload Definition"]
    P["Python Firmware Generator"]

    W --> P

    P --> C["CPU HEX Image"]
    P --> G["GPU HEX Image"]
    P --> R["Golden Reference Results"]

    C --> RTL["RTL Simulation"]
    G --> RTL

    RTL --> ACT["Observed Results"]

    ACT --> COMP["Comparison"]
    R --> COMP

    COMP --> PASS["Pass or Fail"]
```

**Figure 28.** Automated firmware and reference-result generation.

This allows workload parameters to be changed systematically.

These include array dimensions, launch counts, CPU workloads, memory-access patterns, DMA spacing and arbitration policies.

## 12.4 RTL simulation tools

| Tool | Purpose |
|---|---|
| Icarus Verilog | Functional simulation and independent RTL checks |
| Verilator | High-speed compiled RTL simulation |
| Python | Firmware generation, golden models and analysis |
| GTKWave | Signal and waveform inspection |
| Vivado Simulator | FPGA-oriented functional, UVM and timing simulation |
| Yosys | Selected bounded formal verification tasks |

---

# 13. Developing the performance model

This section contains the central research contribution of our IEEE CAL work.

The objective was to determine when sharing memory becomes less efficient than copying data into private memory.

## 13.1 Understanding computational reuse

Consider a GPU workload that executes repeatedly on a dataset.

We denote the number of GPU launches per job using \(R\).

With shared memory, the GPU can immediately access the input.

With DMA, the system first transfers the input into accelerator memory.

However, once the data is present in accelerator memory, subsequent launches can reuse it.

```mermaid
flowchart TB

    subgraph UMA["Shared SRAM"]
        U1["Initialize Data"]
        U2["Launch 1"]
        U3["Launch 2"]
        U4["Launch R"]
        U5["Read Results"]

        U1 --> U2 --> U3 --> U4 --> U5
    end

    subgraph DMA["Private SRAM with DMA"]
        D1["Initialize Data"]
        D2["Upload Once"]
        D3["Launch 1"]
        D4["Launch 2"]
        D5["Launch R"]
        D6["Download Once"]

        D1 --> D2 --> D3 --> D4 --> D5 --> D6
    end

    style UMA fill:#dcfce7
    style DMA fill:#dbeafe
```

**Figure 29.** Reusing accelerator-resident data over multiple launches.

A simplified linear model is

\[
T_U(R)=F_U+R C_U
\]

\[
T_D(R)=F_D+R C_D
\]

Where

- \(F_U\) is the fixed shared-memory cost.
- \(F_D\) is the fixed DMA cost.
- \(C_U\) is the recurring shared-memory cost.
- \(C_D\) is the recurring DMA-system cost.

Initially, DMA may require more time because of the data transfer.

\[
F_D>F_U
\]

However, independent memory ports may reduce its recurring execution cost.

\[
C_D<C_U
\]

The point at which both execution times become equal is

\[
F_U+RC_U=F_D+RC_D
\]

Rearranging,

\[
\boxed{
R^*=\frac{F_D-F_U}{C_U-C_D}
}
\]

This equation describes a simplified crossover point.

For an integer launch count, assuming a positive deficit and positive recurring saving, the first strict DMA win occurs at

\[
R_{\mathrm{win}}=
\left\lfloor R^*\right\rfloor+1
\]

### Conceptual crossover graph

```mermaid
xychart-beta
    title "Illustrative memory architecture crossover"
    x-axis "GPU launches per job" [1, 2, 3, 4, 5, 6, 7, 8]
    y-axis "Execution cycles" 0 --> 1000
    line [100, 200, 300, 400, 500, 600, 700, 800]
    line [300, 360, 420, 480, 540, 600, 660, 720]
```

**Figure 30.** Conceptual example. The first line represents UMA and the second represents DMA. Both require 600 cycles at six launches. These values illustrate the model and are not experimental measurements.

---

## 13.2 Why a simple linear model is insufficient

A linear model assumes that every additional launch contributes an identical amount of execution time.

Our experiments demonstrated that this assumption can fail.

Three factors are particularly important.

1. The first launch may overlap DMA activity.
2. The final output may reside in a different buffer depending on the launch count.
3. The CPU workload may change between launches.

Simply subtracting two complete execution times can incorrectly combine these effects.

For example,

\[
T(3)-T(2)
\]

may contain both the cost of one additional launch and the cost of terminating in a different output buffer.

Repeatedly extrapolating this difference can accumulate prediction errors.

---

## 13.3 Dependent GPU workloads

To ensure that every repeated launch performs meaningful computation, we implemented dependent workloads.

Each launch consumes the output generated by the previous launch.

\[
X^{(r+1)}=f(X^{(r)},W)
\]

Here, \(W\) represents coefficients or other fixed input data.

Two state buffers alternate roles.

```mermaid
flowchart LR

    A["State Buffer A<br/>Initial State"]

    G1["GPU Launch 1"]

    B["State Buffer B<br/>Updated State"]

    G2["GPU Launch 2"]

    A2["State Buffer A<br/>Updated State"]

    G3["GPU Launch 3"]

    B2["State Buffer B<br/>Updated State"]

    A --> G1 --> B --> G2 --> A2 --> G3 --> B2

    style A fill:#dbeafe
    style A2 fill:#dbeafe
    style B fill:#dcfce7
    style B2 fill:#dcfce7
```

**Figure 31.** Alternating state buffers for dependent computation.

The coefficient region remains unchanged.

The memory-address mapper exchanges the input and output state windows, allowing the same GPU firmware to execute successive iterations.

### Evaluated dependent workloads

| Kernel | Computation |
|---|---|
| Affine | \(3x_i+w_i\) |
| Quadratic | \(2x_i^2+x_i+w_i\) |
| Stencil | Weighted neighboring state values |
| FIR | Four-tap weighted accumulation |
| Mixed | \(x_i+w_0x_{i+16}+x_ix_{i+32}\) |
| Matrix | \(XW\), using 16 × 16 matrices |

The arithmetic is performed modulo \(2^{16}\).

The software reference model calculates every intermediate iteration and rejects measured sequences that repeat an earlier output state within the same job.

---

## 13.4 Resident launch interval estimation

We introduced a hardware counter that measures the intervals between accepted GPU launch commands.

Consider the following timeline.

```mermaid
flowchart LR

    A["Initialization"]
    B["Launch 1"]
    C["Launch 2"]
    D["Launch 3"]
    E["Launch 4"]
    F["Final Readback"]

    A --> B

    B -->|"Initial overlap"| C

    C -->|"Resident interval 1"| D

    D -->|"Resident interval 2"| E

    E --> F

    style B fill:#fee2e2
    style C fill:#dcfce7
    style D fill:#dcfce7
    style E fill:#dcfce7
    style F fill:#fef3c7
```

**Figure 32.** Separation of launch-to-launch execution from initialization and termination.

The first launch is special because it can overlap data transfer.

We therefore use intervals beginning with the second accepted launch.

Let \(a_{m,j,r}\) represent the accepted launch timestamp for

- Memory organization \(m\).
- Job \(j\).
- Launch number \(r\).

The recurring cost over a period of \(L\) launches is

\[
\boxed{
C_m(L)=
\sum_{j=1}^{J}
\left(a_{m,j,L+2}-a_{m,j,2}\right)
}
\]

The predicted execution time is then

\[
\boxed{
\widehat T_m(R)=
T_m(q)+
\frac{R-q}{L}C_m(L)
}
\]

Here, \(q\) is a measured short-run anchor that matches the target's execution phase.

This equation allows us to obtain the recurring cost from internal execution events while retaining the correct initialization and termination behavior.

---

## 13.5 A worked numerical example using actual hardware measurements

Consider our mixed workload.

The hardware calibration measurements were

| Measurement | Precise UMA | Overlap DMA |
|---|---:|---:|
| \(T(2)\) | 3,823 | 8,072 |
| \(T(3)\) | 5,739 | 9,524 |
| Resident interval | 1,916 | 1,452 |

For eleven launches, we use the odd anchor \(T(3)\).

### Predicting UMA

\[
T_P(11)=5739+(11-3)\times1916
\]

\[
T_P(11)=5739+15328
\]

\[
\boxed{T_P(11)=21067}
\]

### Predicting DMA

\[
T_D(11)=9524+(11-3)\times1452
\]

\[
T_D(11)=9524+11616
\]

\[
\boxed{T_D(11)=21140}
\]

The predicted difference is

\[
21140-21067=73
\]

Precise UMA should win by 73 cycles.

For twelve launches, we use the even anchor \(T(2)\).

\[
T_P(12)=3823+10\times1916
\]

\[
\boxed{T_P(12)=22983}
\]

\[
T_D(12)=8072+10\times1452
\]

\[
\boxed{T_D(12)=22592}
\]

The difference becomes

\[
22592-22983=-391
\]

DMA should win by 391 cycles.

Both predictions were subsequently confirmed on the physical FPGA.

---

## 13.6 Handling periodic CPU workloads

The CPU does not necessarily perform the same amount of work during every GPU launch.

We therefore evaluated three scheduling patterns.

### Fixed workload

```mermaid
flowchart LR
    A["b"] --> B["b"] --> C["b"] --> D["b"] --> E["b"] --> F["b"]
```

### Alternating workload

```mermaid
flowchart LR
    A["b"] --> B["2b + 1"] --> C["b"] --> D["2b + 1"] --> E["b"] --> F["2b + 1"]

    style A fill:#dbeafe
    style C fill:#dbeafe
    style E fill:#dbeafe
    style B fill:#fef3c7
    style D fill:#fef3c7
    style F fill:#fef3c7
```

### Three-phase workload

```mermaid
flowchart LR
    A["b"] --> B["2b + 1"] --> C["3b + 2"] --> D["b"] --> E["2b + 1"] --> F["3b + 2"]

    style A fill:#dbeafe
    style D fill:#dbeafe
    style B fill:#fef3c7
    style E fill:#fef3c7
    style C fill:#dcfce7
    style F fill:#dcfce7
```

Each block represents a group of sixteen CPU scratch-memory reads.

Because the output buffers alternate between two states, the complete repeating schedule can be estimated using

\[
L=\operatorname{lcm}(p,2)
\]

where \(p\) is the period of the CPU workload.

| CPU schedule | CPU period | Buffer period | Combined period |
|---|---:|---:|---:|
| Fixed | 1 | 2 | 2 |
| Alternating | 2 | 2 | 2 |
| Three-phase | 3 | 2 | 6 |

For fixed demand, a single resident interval can also be used with separate even and odd anchors when the recurring intervals are invariant.

The combined period is a candidate for restoring the schedule. Repeating the CPU phase and buffer identity alone cannot guarantee that every possible hardware state repeats.

---

# 14. RTL simulation results

The dependent-workload experiments involved 7,928 RTL simulations across five experiment sets.

## 14.1 Verification coverage

| Metric | Result |
|---|---:|
| RTL simulations | 7,928 |
| Dependent kernel families | 6 |
| RTL hardware variants | 16 |
| GPU output words checked | 73,604,288 |
| CPU readbacks checked | 3,203,200 |
| Fixed-demand test decisions | 768 |
| Alternating-demand decisions | 384 |
| Three-phase decisions | 432 |

## 14.2 Memory organization selection accuracy

For each test configuration, the model selects the memory organization expected to complete the workload in the fewest marker cycles.

| Selection method | Optimal decisions | Accuracy |
|---|---:|---:|
| Always global UMA | 328/768 | 42.71% |
| Always precise UMA | 449/768 | 58.46% |
| Always DMA | 319/768 | 41.54% |
| Isolated-job prediction | 751/768 | 97.79% |
| Two execution totals (1,2) | 764/768 | 99.48% |
| Two execution totals (2,3) | 767/768 | 99.87% |
| Least-squares regression | 768/768 | 100% |
| Resident launch interval | 768/768 | 100% |
| Resident interval with parity | 768/768 | 100% |

```mermaid
xychart-beta
    title "Memory organization selection accuracy"
    x-axis ["Global", "Precise", "DMA", "Isolated", "Two12", "Two23", "OLS", "Interval"]
    y-axis "Accuracy (%)" 0 --> 100
    bar [42.71, 58.46, 41.54, 97.79, 99.48, 99.87, 100, 100]
```

**Figure 33.** Memory organization selection accuracy across 768 fixed-demand decisions.

An important observation is that the majority of the prediction techniques perform well under fixed demand.

A claim of 100% accuracy alone would therefore exaggerate the significance of the proposed technique.

Of the 768 comparisons, 328 contain tied optimal designs.

After removing ties, the results are

| Predictor | Correct unique winners |
|---|---:|
| Two-point prediction using 2 and 3 | 439/440 |
| Least squares | 440/440 |
| Resident interval | 440/440 |

The main benefit of the resident interval approach is the reduction in calibration effort.

---

## 14.3 Calibration cost

Calibration requires executing short workloads to obtain information about each memory organization.

We measured the total calibration cycles, including initialization and verification.

| Method | Median calibration cycles |
|---|---:|
| Isolated jobs | 20,374 |
| Two totals (1,2) | 104,403 |
| Two totals (2,3) | 118,246 |
| Least squares | 167,595 |
| Resident interval | 61,332 |
| Interval with parity | 118,246 |

```mermaid
xychart-beta
    title "Median calibration cost"
    x-axis ["Isolated", "Two12", "Two23", "OLS", "Interval", "Parity"]
    y-axis "Calibration cycles" 0 --> 180000
    bar [20374, 104403, 118246, 167595, 61332, 118246]
```

**Figure 34.** Calibration cost across the three candidate memory organizations. Lower is better.

The resident interval model requires

\[
\frac{61332}{167595}\times100
=36.6\%
\]

of the median calibration cycles required by least squares.

Therefore, the reduction is approximately

\[
\boxed{63.4\%}
\]

This is a reduction in profiling effort. It does not imply a 63.4% improvement in application execution speed.

---

## 14.4 Effect of periodic CPU activity

| Workload | Prediction method | Incorrect decisions |
|---|---|---:|
| Fixed | Single resident interval | 0/768 |
| Alternating | Single resident interval | 26/384 |
| Alternating | Terminal-buffer correction alone | 27/384 |
| Alternating | Matched two-step period | 0/384 |
| Three-phase | Two-step period | 23/432 |
| Three-phase | Matched six-step period | 0/432 |
| Unexpected demand change | Previously calibrated model | 54/192 |

```mermaid
xychart-beta
    title "Prediction errors under changing CPU demand"
    x-axis ["Fixed", "Alt-L1", "Alt-L2", "Triple-L2", "Triple-L6", "Unseen"]
    y-axis "Incorrect decisions" 0 --> 60
    bar [0, 26, 0, 23, 0, 54]
```

**Figure 35.** Incorrect decisions under different scheduling conditions. The experiment sets have different numbers of test cases.

The unexpected workload change is particularly important.

The CPU workload remains stable during calibration and permanently increases at launch nine.

Since the calibration traces contain no information about that transition, the model cannot anticipate the change.

This establishes an explicit limitation of the proposed approach.

---

# 15. Vivado FPGA implementation

After verifying the RTL functionality, the next objective was to determine whether the design could be physically implemented within an FPGA.

We selected the AMD Kria KD240 development platform.

## 15.1 Target platform

| Parameter | Specification |
|---|---|
| Development board | AMD Kria KD240 |
| System-on-module | Kria K24 |
| FPGA device | `xck24-ubva530-2LV-c` |
| Vivado version | 2025.2 |
| Target clock frequency | 100 MHz |
| Target clock period | 10 ns |

The Kria platform contains a Processing System (PS) and Programmable Logic (PL).

The PS runs Linux and PYNQ.

The PL implements our custom RISC-V processor, SIMT GPU, memory subsystem and performance counters.

```mermaid
flowchart TB

    subgraph BOARD["AMD Kria KD240"]

        subgraph PS["Processing System"]
            ARM["ARM Processor"]
            OS["Ubuntu Linux"]
            PY["PYNQ and Jupyter"]
            DDR["System DDR"]

            PY --> OS --> ARM
            ARM <--> DDR
        end

        AXI["AXI Interconnect"]

        subgraph PL["Programmable Logic"]
            WRAP["AXI4-Lite Wrapper"]
            CPU["Custom RISC-V CPU"]
            GPU["Custom SIMT GPU"]
            MEM["On-Chip SRAM"]
            CNT["Performance Counters"]

            WRAP --> CPU
            CPU --> GPU
            CPU <--> MEM
            GPU <--> MEM
            CPU --> CNT
            GPU --> CNT
        end

        ARM <--> AXI
        AXI <--> WRAP

    end

    style PS fill:#dbeafe,stroke:#2563eb
    style PL fill:#dcfce7,stroke:#16a34a
    style AXI fill:#fef3c7
```

**Figure 36.** Processing System and Programmable Logic integration on the KD240.

The ARM processor running PYNQ is separate from our custom RISC-V CPU.

The ARM acts as the external experiment controller. The RISC-V CPU coordinates GPU execution inside the FPGA.

---

## 15.2 Vivado implementation workflow

```mermaid
flowchart TD

    A["Verilog and SystemVerilog Sources"]
    B["Firmware HEX Files"]
    C["Timing Constraints"]
    D["RTL Elaboration"]
    E["Synthesis"]
    F["Technology Mapping"]
    G["Logic Optimization"]
    H["Placement"]
    I["Physical Optimization"]
    J["Routing"]
    K["Static Timing Analysis"]
    L["Design Rule Checks"]
    M{"All Required Checks Pass?"}
    N["Bitstream Generation"]
    O["Hardware Handoff File"]
    P["PYNQ Overlay Package"]
    Q["Modify RTL or Constraints"]

    A --> D
    B --> D
    D --> E --> F --> G --> H --> I --> J
    C --> K
    J --> K --> L --> M

    M -->|"Yes"| N
    M -->|"No"| Q
    Q --> D

    N --> P
    O --> P

    style E fill:#dbeafe
    style H fill:#fef3c7
    style J fill:#ede9fe
    style P fill:#dcfce7
```

**Figure 37.** FPGA implementation flow from RTL to a PYNQ-compatible overlay.

### RTL elaboration

Vivado examines the module hierarchy, parameters, port connections and generated hardware structures.

### Synthesis

The RTL is translated into a hardware netlist containing FPGA primitives.

These include

- Look-Up Tables (LUTs).
- Flip-Flops (FFs).
- Block RAM (BRAM).
- DSP blocks.
- Multiplexers.
- Carry chains.

### Placement

Vivado assigns the synthesized components to physical locations within the FPGA.

### Routing

The placed components are connected using the FPGA's programmable routing network.

### Timing analysis

Vivado determines whether signals can travel between registers within the required clock period.

### Bitstream generation

The routed hardware design is converted into a configuration file capable of programming the FPGA.

---

# 16. Understanding FPGA timing

At 100 MHz, the available clock period is

\[
T_{\mathrm{clock}}=
\frac{1}{100\times10^6}
\]

\[
\boxed{T_{\mathrm{clock}}=10\text{ ns}}
\]

Consider a combinational logic path between two registers.

```mermaid
flowchart LR

    CLK["Clock"]

    R1["Source Register"]
    LOGIC["Combinational Logic"]
    ROUTE["Routing Delay"]
    R2["Destination Register"]

    CLK -.-> R1
    CLK -.-> R2

    R1 -->|"Clock-to-Q"| LOGIC
    LOGIC --> ROUTE
    ROUTE --> R2

    style R1 fill:#dbeafe
    style R2 fill:#dbeafe
    style LOGIC fill:#fef3c7
    style ROUTE fill:#fee2e2
```

**Figure 38.** Register-to-register timing path.

A simplified setup timing constraint is

\[
T_{CQ}+T_{\mathrm{logic}}+
T_{\mathrm{routing}}+T_{\mathrm{setup}}
\leq T_{\mathrm{clock}}
\]

Actual FPGA timing analysis additionally includes clock skew, uncertainty and other device-specific timing effects.

The setup slack is the difference between required and actual arrival time.

\[
Slack=T_{\mathrm{required}}-T_{\mathrm{arrival}}
\]

### Important timing metrics

| Metric | Meaning |
|---|---|
| WNS | Worst negative setup slack |
| TNS | Total negative setup slack |
| WHS | Worst hold slack |
| THS | Total negative hold slack |
| WPWS | Worst pulse-width slack |

A positive worst slack indicates that the analyzed paths satisfy the corresponding timing requirement.

---

# 17. Vivado implementation results

## 17.1 Initial FPGA implementation

Our earlier default addition system was implemented on two FPGA devices at 50 MHz.

| Resource | Zynq-7000 | Kria K24 |
|---|---:|---:|
| LUTs | 11,405 | 11,844 |
| Flip-flops | 6,749 | 6,774 |
| RAMB18 primitives | 16 | 16 |
| WNS | +0.838 ns | +9.000 ns |
| Target frequency | 50 MHz | 50 MHz |

These were early standalone implementation results.

The subsequent research designs incorporated additional memory capabilities, DMA engines, computational paths and measurement infrastructure.

---

## 17.2 Optimized FIR implementations at 100 MHz

After optimizing the computational lanes, three separate FIR architectures were implemented at 100 MHz.

| Resource | Global UMA | Serial DMA | Overlap DMA |
|---|---:|---:|---:|
| LUTs | 18,543 | 20,718 | 20,728 |
| Flip-flops | 11,425 | 12,024 | 12,017 |
| BRAM tiles | 8 | 2 | 2 |
| DSP blocks | 16 | 16 | 16 |
| WNS (ns) | 0.798 | 1.002 | 1.196 |
| WHS (ns) | 0.019 | 0.040 | 0.012 |
| Timing | PASS | PASS | PASS |

### LUT utilization graph

```mermaid
xychart-beta
    title "Post-route LUT utilization at 100 MHz"
    x-axis ["Global UMA", "Serial DMA", "Overlap DMA"]
    y-axis "LUT count" 0 --> 24000
    bar [18543, 20718, 20728]
```

### Flip-flop utilization graph

```mermaid
xychart-beta
    title "Post-route register utilization"
    x-axis ["Global UMA", "Serial DMA", "Overlap DMA"]
    y-axis "Flip-flops" 0 --> 14000
    bar [11425, 12024, 12017]
```

### Setup slack graph

```mermaid
xychart-beta
    title "Worst setup slack at 100 MHz"
    x-axis ["Global UMA", "Serial DMA", "Overlap DMA"]
    y-axis "Slack in ns" 0 --> 1.4
    bar [0.798, 1.002, 1.196]
```

Global UMA uses 2,185 fewer LUTs than overlapping DMA.

\[
\frac{20728-18543}{20728}\times100
=10.54\%
\]

However, the shared implementation uses six additional BRAM tiles.

This illustrates why architectural area comparisons should account for different types of FPGA resources.

---

## 17.3 Post-route timing simulation

We also performed maximum-delay post-route simulations using the implemented designs.

These simulations incorporate delays obtained from physical implementation.

| Architecture | RTL cycles | Post-route cycles | Outputs verified |
|---|---:|---:|---:|
| Global UMA | 2,839 | 2,839 | 512/512 |
| Serial DMA | 5,143 | 5,143 | 512/512 |
| Overlap DMA | 3,603 | 3,603 | 512/512 |

All three optimized FIR designs passed their recorded post-route timing simulations.

```mermaid
xychart-beta
    title "FIR execution latency at 100 MHz"
    x-axis ["Global UMA", "Serial DMA", "Overlap DMA"]
    y-axis "Execution time in microseconds" 0 --> 60
    bar [28.39, 51.43, 36.03]
```

**Figure 39.** Post-route simulated execution latency for the FIR workload.

The execution-time reduction of UMA compared with serial DMA is

\[
\frac{5143-2839}{5143}\times100
=44.80\%
\]

The reduction compared with overlapping DMA is

\[
\frac{3603-2839}{3603}\times100
=21.20\%
\]

The stronger overlapping baseline is important because it reduces the apparent advantage of shared memory.

---

# 18. Vivado implementation of the eleven research configurations

For the dependent-workload research, we developed eleven FPGA overlay configurations.

Each overlay contains two complete candidate systems.

- A shared-memory system.
- A separate-memory system with overlapping DMA.

Each system contains two selectable firmware banks.

This enables multiple experiments without reprogramming the FPGA between individual comparisons.

## 18.1 Dual-system architecture

```mermaid
flowchart TB

    PS["ARM Processing System"]
    AXI["AXI SmartConnect"]

    PS <--> AXI

    subgraph SHARED["Shared-Memory Candidate"]
        W1["AXI Wrapper"]
        F1["Firmware A / B"]
        C1["RISC-V CPU"]
        G1["SIMT GPU"]
        M1["16 KiB Shared SRAM"]
        P1["Performance Counters"]

        W1 --> F1 --> C1
        C1 --> G1
        C1 <--> M1
        G1 <--> M1
        C1 --> P1
        G1 --> P1
        P1 --> W1
    end

    subgraph SPLIT["Overlapping DMA Candidate"]
        W2["AXI Wrapper"]
        F2["Firmware A / B"]
        C2["RISC-V CPU"]
        G2["SIMT GPU"]
        H2["8 KiB CPU SRAM"]
        D2["DMA Engine"]
        M2["8 KiB GPU SRAM"]
        P2["Performance Counters"]

        W2 --> F2 --> C2
        C2 --> G2
        C2 <--> H2
        H2 <--> D2
        D2 <--> M2
        M2 <--> G2
        C2 --> P2
        G2 --> P2
        P2 --> W2
    end

    AXI <-->|"0xA0000000"| W1
    AXI <-->|"0xA0001000"| W2

    style SHARED fill:#dcfce7,stroke:#16a34a
    style SPLIT fill:#dbeafe,stroke:#2563eb
```

**Figure 40.** Dual-system physical implementation used for the dependent-workload experiments.

Each architecture has its own CPU, GPU and memory resources.

The host measures them sequentially under the same FPGA configuration.

---

## 18.2 Configuration definitions

| Configuration | Workload | Shared policy | Launch counts |
|---|---|---|---|
| `mix_cal` | Mixed calibration | Precise | 2, 3 |
| `mix_switch` | Mixed crossover | Precise | 11, 12 |
| `mix_global` | Mixed comparison | Global | 11, 12 |
| `mat_switch` | Matrix crossover | Global | 19, 20 |
| `fir_cal` | Alternating FIR calibration | Precise | 3, 4 |
| `fir_long` | Alternating FIR prediction | Precise | 13, 22 |
| `mat_slow` | Paced matrix | Precise | 22, 23 |
| `mat_triple` | Three-phase matrix | Precise | 8, 31 |
| `mat_phase_a` | Matrix calibration | Precise | 3, 4 |
| `mat_phase_b` | Matrix calibration | Precise | 5, 6 |
| `mat_phase_c` | Matrix calibration | Precise | 7, 8 |

## 18.3 Complete post-implementation results

| Configuration | LUTs | FFs | CLB utilization | WNS (ns) | WHS (ns) |
|---|---:|---:|---:|---:|---:|
| mix_cal | 44,664 | 25,729 | 90.06% | 1.180 | 0.011 |
| mix_switch | 44,604 | 25,726 | 90.25% | 1.156 | 0.012 |
| mix_global | 43,004 | 25,555 | 89.65% | 0.319 | 0.013 |
| mat_switch | 42,449 | 25,586 | 87.20% | 0.768 | 0.011 |
| fir_cal | 43,467 | 25,691 | 88.39% | 1.279 | 0.010 |
| fir_long | 43,352 | 25,699 | 89.00% | 0.969 | 0.013 |
| mat_slow | 42,934 | 25,650 | 88.31% | 0.533 | 0.008 |
| mat_triple | 42,971 | 25,646 | 89.56% | 0.781 | 0.015 |
| mat_phase_a | 42,960 | 25,642 | 87.55% | 0.853 | 0.012 |
| mat_phase_b | 42,968 | 25,639 | 89.29% | 1.102 | 0.015 |
| mat_phase_c | 42,965 | 25,650 | 88.17% | 1.001 | 0.010 |

Every configuration uses

- 32 DSP blocks.
- 11 BRAM tiles.
- A nominal 100 MHz clock.
- A minimum pulse-width slack of 3.500 ns.

All eleven configurations achieved timing closure.

### Graph 1 — LUT utilization across all eleven configurations

The configuration numbers follow the order of the preceding table.

```mermaid
xychart-beta
    title "LUT utilization across eleven FPGA configurations"
    x-axis ["C1", "C2", "C3", "C4", "C5", "C6", "C7", "C8", "C9", "C10", "C11"]
    y-axis "LUT count" 0 --> 50000
    bar [44664, 44604, 43004, 42449, 43467, 43352, 42934, 42971, 42960, 42968, 42965]
```

### Graph 2 — Worst setup slack

```mermaid
xychart-beta
    title "Post-route setup slack at 100 MHz"
    x-axis ["C1", "C2", "C3", "C4", "C5", "C6", "C7", "C8", "C9", "C10", "C11"]
    y-axis "Setup slack in ns" 0 --> 1.4
    bar [1.180, 1.156, 0.319, 0.768, 1.279, 0.969, 0.533, 0.781, 0.853, 1.102, 1.001]
```

### Graph 3 — Worst hold slack

```mermaid
xychart-beta
    title "Post-route hold slack"
    x-axis ["C1", "C2", "C3", "C4", "C5", "C6", "C7", "C8", "C9", "C10", "C11"]
    y-axis "Hold slack in picoseconds" 0 --> 18
    bar [11, 12, 13, 11, 10, 13, 8, 15, 12, 15, 10]
```

### Interpretation

The minimum setup slack was observed in `mix_global`.

\[
WNS_{\min}=0.319\text{ ns}
\]

The minimum hold slack was observed in `mat_slow`.

\[
WHS_{\min}=0.008\text{ ns}
\]

Both margins satisfy the analyzed timing constraints.

The relatively high CLB occupancy and small hold margins indicate that future architectural extensions will require careful physical implementation.

The reports also contain 129 noncritical design-rule warnings per configuration, primarily DSP pipelining recommendations.

These resource measurements describe the entire dual-system overlay, including its AXI interconnect and measurement infrastructure. They cannot independently establish the resource cost of each arbitration policy.

---

# 19. PYNQ hardware implementation

After generating the bitstreams, we needed a mechanism to communicate with the FPGA from software.

We used PYNQ running on the Kria KD240's ARM processing system.

## 19.1 What is PYNQ doing?

PYNQ allows Python applications to interact with programmable logic.

In our project, Python is responsible for

- Loading FPGA configurations.
- Accessing memory-mapped control registers.
- Selecting firmware banks.
- Starting hardware experiments.
- Reading performance counters.
- Retrieving computation results.
- Comparing hardware results against reference models.
- Exporting measurement data.

The actual RISC-V and GPU computations execute in programmable logic.

```mermaid
flowchart TB

    USER["User"]
    JUP["Jupyter Notebook"]
    PY["Python Experiment Controller"]
    PYNQ["PYNQ Overlay and MMIO API"]
    AXI["AXI4-Lite Interconnect"]
    WRAP["Custom Hardware Wrapper"]

    subgraph HW["FPGA Hardware"]
        CPU["RISC-V CPU"]
        GPU["SIMT GPU"]
        SRAM["Memory System"]
        COUNT["Hardware Counters"]

        CPU --> GPU
        CPU <--> SRAM
        GPU <--> SRAM
        CPU --> COUNT
        GPU --> COUNT
    end

    USER --> JUP
    JUP --> PY
    PY <--> PYNQ
    PYNQ <--> AXI
    AXI <--> WRAP

    WRAP --> CPU
    COUNT --> WRAP
    SRAM --> WRAP

    style HW fill:#dcfce7
    style PYNQ fill:#dbeafe
```

**Figure 41.** PYNQ software-to-hardware communication workflow.

---

## 19.2 Bitstream and hardware handoff files

Each FPGA configuration requires a matching pair of files.

| File | Purpose |
|---|---|
| `.bit` | Programs FPGA logic and routing |
| `.hwh` | Describes IP blocks, interfaces and address mappings |
| `.json` | Contains expected experiment configuration, counters and outputs |
| `.ipynb` | Controls the experiments and analyzes results |

The physical hardware experiments use the same notebook to load all eleven configurations.

## 19.3 AXI4-Lite register interface

The shared-memory system is mapped at

```text
0xA0000000
```

The overlapping DMA system is mapped at

```text
0xA0001000
```

Each system occupies a 4 KiB AXI address window.

The dependent-workload wrapper exposes the following registers.

| Offset | Function |
|---|---|
| `0x00` | Experiment command |
| `0x04` | Execution status |
| `0x08` | Marker execution cycles |
| `0x0C` | GPU busy cycles |
| `0x10` | DMA busy cycles |
| `0x14` | Simultaneous GPU and DMA cycles |
| `0x18` | DMA word count |
| `0x1C` | Checked output count |
| `0x20` | Total execution cycles |
| `0x24` | Peripheral identification |
| `0x28` | Memory architecture identification |
| `0x2C` | Selected firmware command |
| `0x30` | Completed batch counter |
| `0x34` | Resident interval counter |
| `0x38` | CPU wait cycles |
| `0x3C` | GPU wait cycles |
| `0x40` | Joint memory grants |
| `0x44` | Accepted GPU launch count |
| `0x48` | Configuration identifier |
| `0x800–0xFFC` | 512 output words |

These registers allow us to obtain cycle-level hardware measurements directly from the FPGA.

---

## 19.4 Loading the FPGA overlay

A simplified example of the PYNQ implementation is shown below.

```python
from pynq import Overlay, MMIO, Clocks

overlay = Overlay("overlays/mix_switch.bit")

Clocks.fclk0_mhz = 100.0

assert abs(Clocks.fclk0_mhz - 100.0) < 0.1

uma = MMIO(0xA0000000, 4096)
dma = MMIO(0xA0001000, 4096)
```

The experiment controller can subsequently launch a workload.

```python
import time

def run_experiment(port, command):
    before = port.read(0x30)

    port.write(0x00, command)

    deadline = time.monotonic() + 3

    while True:
        status = port.read(0x04)

        if status & 4:
            raise RuntimeError("Hardware error")

        if status == 2:
            break

        if time.monotonic() > deadline:
            raise TimeoutError("Hardware timeout")

    after = port.read(0x30)

    assert (after - before) % (2**32) == 1

    cycles = port.read(0x08)

    return cycles
```

The configuration `mix_switch` contains two firmware banks.

```python
uma_11 = run_experiment(uma, 26)
dma_11 = run_experiment(dma, 26)

uma_12 = run_experiment(uma, 27)
dma_12 = run_experiment(dma, 27)
```

Here, commands 26 and 27 select firmware banks associated with eleven and twelve launches respectively.

The complete experimental notebook performs additional integrity, address, counter, clock and output checks.

---

# 20. Physical hardware verification methodology

The physical experiment campaign was designed to reduce the possibility of incorrect measurements caused by stale results, incorrect overlays or incomplete transactions.

```mermaid
flowchart TD

    A["Start Experiment"]
    B["Verify Board Identity"]
    C["Verify Bitstream and HWH Hashes"]
    D["Validate AXI Address Map"]
    E["Load Overlay"]
    F["Verify 100 MHz Clock"]
    G["Select Architecture"]
    H["Select Firmware Bank"]
    I["Read Previous Batch Counter"]
    J["Start Hardware"]
    K["Wait for Completion"]
    L["Validate Batch Increment"]
    M["Read Performance Counters"]
    N["Read 512 Output Words"]
    O{"Matches Reference?"}
    P["Save Trial Record"]
    Q{"30 Repetitions Complete?"}
    R{"All Configurations Complete?"}
    S["Generate CSV and JSONL Results"]
    FAIL["Stop and Record Failure"]

    A --> B --> C --> D --> E --> F
    F --> G --> H --> I --> J --> K --> L --> M --> N --> O

    O -->|"No"| FAIL
    O -->|"Yes"| P

    P --> Q
    Q -->|"No"| G
    Q -->|"Yes"| R

    R -->|"No"| E
    R -->|"Yes"| S

    style FAIL fill:#fee2e2
    style S fill:#dcfce7
```

**Figure 42.** Automated PYNQ hardware verification procedure.

An important issue was discovered during initial hardware testing.

Although the bitstreams were implemented for 100 MHz, the board initially reported an FPGA clock of approximately 150 MHz.

The measurement process stopped before collecting experimental data.

The notebook was updated to explicitly configure and verify the FPGA clock.

The final measured clock was

\[
\boxed{99.999\text{ MHz}}
\]

All reported dependent-workload hardware measurements were collected at this frequency.

---

# 21. PYNQ hardware results

## 21.1 Original FIR experiment

The initial hardware experiments compared three memory organizations using a four-job FIR workload.

| Architecture | Execution cycles | Nominal latency | Speedup over serial DMA |
|---|---:|---:|---:|
| Global UMA | 2,839 | 28.39 µs | 1.81× |
| Serial DMA | 5,143 | 51.43 µs | 1.00× |
| Overlap DMA | 3,603 | 36.03 µs | 1.43× |

```mermaid
xychart-beta
    title "FIR hardware execution cycles"
    x-axis ["Global UMA", "Serial DMA", "Overlap DMA"]
    y-axis "Clock cycles" 0 --> 6000
    bar [2839, 5143, 3603]
```

For this workload, shared memory requires the fewest execution cycles.

However, increasing data reuse changes the result.

---

## 21.2 Original FIR reuse crossover

The independent FIR reuse experiment produced the following physical measurements.

| Launches per job | UMA cycles | Overlap DMA cycles | Winner |
|---:|---:|---:|---|
| 26 | 75,799 | 75,838 | UMA by 39 |
| 27 | 78,715 | 78,686 | DMA by 29 |

```mermaid
xychart-beta
    title "Independent FIR crossover"
    x-axis "Launches per job" [26, 27]
    y-axis "DMA minus UMA cycles" -40 --> 50
    bar [39, -29]
```

**Figure 43.** Physical crossover between shared memory and overlapping DMA.

A positive difference means that shared memory completes earlier.

A negative difference means that overlapping DMA completes earlier.

This experiment demonstrates that a single additional launch can reverse the preferred architecture.

All twenty paired comparisons reproduced the expected results.

---

# 22. Physical hardware results for the IEEE CAL research

## 22.1 Overall hardware verification

| Metric | Result |
|---|---:|
| Physical board | Kria KD240 |
| PYNQ version | 3.0.1 |
| FPGA clock | 99.999 MHz |
| FPGA configurations | 11 |
| Memory systems per configuration | 2 |
| Firmware banks per system | 2 |
| Repetitions per combination | 30 |
| Distinct experimental combinations | 44 |
| Total measurement batches | 1,320 |
| Output words per batch | 512 |
| Total verified output words | 675,840 |
| Incorrect output words | 0 |
| RTL counter mismatches | 0 |
| Cross-image predictions | 10 |
| Maximum prediction error | 0 cycles |

The total number of measurement batches is

\[
11\times2\times2\times30=1320
\]

The total number of verified output words is

\[
1320\times512=675840
\]

Every experimental combination produced identical hardware marker-cycle counts across its thirty repetitions.

---

## 22.2 Complete measured hardware results

The following table contains the measured marker cycles for all 22 workload and launch-count combinations.

Each row represents two architecture measurements.

| Configuration | R | Shared cycles | DMA cycles | DMA − Shared |
|---|---:|---:|---:|---:|
| Mixed calibration | 2 | 3,823 | 8,072 | +4,249 |
| Mixed calibration | 3 | 5,739 | 9,524 | +3,785 |
| Mixed precise | 11 | 21,067 | 21,140 | +73 |
| Mixed precise | 12 | 22,983 | 22,592 | −391 |
| Mixed global | 11 | 22,651 | 21,140 | −1,511 |
| Mixed global | 12 | 24,711 | 22,592 | −2,119 |
| Matrix global | 19 | 163,929 | 163,970 | +41 |
| Matrix global | 20 | 172,557 | 172,490 | −67 |
| FIR calibration | 3 | 8,119 | 11,864 | +3,745 |
| FIR calibration | 4 | 11,255 | 14,428 | +3,173 |
| FIR long | 13 | 36,279 | 36,904 | +625 |
| FIR long | 22 | 61,943 | 59,500 | −2,443 |
| Paced matrix | 22 | 197,161 | 197,171 | +10 |
| Paced matrix | 23 | 206,123 | 205,695 | −428 |
| Three-phase matrix | 8 | 74,623 | 71,082 | −3,541 |
| Three-phase matrix | 31 | 290,423 | 267,616 | −22,807 |
| Matrix phase A | 3 | 28,151 | 28,364 | +213 |
| Matrix phase A | 4 | 37,091 | 36,908 | −183 |
| Matrix phase B | 5 | 46,475 | 45,450 | −1,025 |
| Matrix phase B | 6 | 56,299 | 53,996 | −2,303 |
| Matrix phase C | 7 | 65,239 | 62,544 | −2,695 |
| Matrix phase C | 8 | 74,623 | 71,082 | −3,541 |

These are measured hardware results from the KD240.

---

## 22.3 Three adjacent architectural crossover points

Three selected crossover boundaries were investigated in detail.

### Mixed workload

```mermaid
xychart-beta
    title "Mixed workload crossover"
    x-axis "GPU launches per job" [11, 12]
    y-axis "DMA minus precise UMA cycles" -450 --> 150
    bar [73, -391]
```

At eleven launches, precise UMA wins by 73 cycles.

At twelve launches, DMA wins by 391 cycles.

### Matrix workload

```mermaid
xychart-beta
    title "Matrix workload crossover"
    x-axis "GPU launches per job" [19, 20]
    y-axis "DMA minus global UMA cycles" -80 --> 60
    bar [41, -67]
```

At nineteen launches, global UMA wins by 41 cycles.

At twenty launches, DMA wins by 67 cycles.

### Paced matrix workload

```mermaid
xychart-beta
    title "Paced matrix workload crossover"
    x-axis "GPU launches per job" [22, 23]
    y-axis "DMA minus precise UMA cycles" -500 --> 100
    bar [10, -428]
```

At twenty-two launches, precise UMA wins by only ten cycles.

At twenty-three launches, DMA wins by 428 cycles.

### Combined crossover graph

```mermaid
xychart-beta
    title "Measured architectural crossover boundaries"
    x-axis ["Mix 11", "Mix 12", "Mat 19", "Mat 20", "Slow 22", "Slow 23"]
    y-axis "DMA minus shared cycles" -500 --> 150
    bar [73, -391, 41, -67, 10, -428]
```

**Figure 44.** Measured cycle differences surrounding three selected crossover boundaries.

When redrawing this graph, I recommend using green bars for positive differences and blue bars for negative differences, with a clearly visible horizontal zero line.

The most interesting result is the ten-cycle margin.

At 100 MHz,

\[
10\times10\text{ ns}=100\text{ ns}
\]

The hardware counters reproduced an architectural ordering separated by approximately 100 nanoseconds.

The paced matrix configuration changes both memory timing and arbitration relative to the other matrix comparison. Consequently, their different crossover locations cannot be attributed exclusively to DMA bandwidth.

---

# 23. How arbitration changes architectural decisions

One of the strongest findings emerged when we compared global and precise memory arbitration.

Consider the mixed workload with eleven launches.

| Memory architecture | Execution cycles |
|---|---:|
| Global UMA | 22,651 |
| Overlapping DMA | 21,140 |
| Precise UMA | 21,067 |

```mermaid
xychart-beta
    title "Effect of arbitration at eleven launches"
    x-axis ["Global UMA", "Overlap DMA", "Precise UMA"]
    y-axis "Execution cycles" 0 --> 25000
    bar [22651, 21140, 21067]
```

If we evaluated only global UMA and overlapping DMA, we would conclude that DMA is the superior architecture.

When precise arbitration is introduced, the result changes.

Precise UMA becomes faster.

The improvement relative to global arbitration is

\[
\frac{22651-21067}{22651}\times100
\]

\[
\boxed{6.99\%}
\]

## 23.1 Investigating the reason

At twelve launches, the hardware counters provide further insight.

| Counter | Global UMA | Precise UMA |
|---|---:|---:|
| Execution cycles | 24,711 | 22,983 |
| CPU wait cycles | 7,296 | 5,568 |
| GPU wait cycles | 1,056 | 1,296 |
| Joint memory grants | 0 | 384 |

### CPU waiting time

```mermaid
xychart-beta
    title "CPU memory wait cycles"
    x-axis ["Global UMA", "Precise UMA"]
    y-axis "Wait cycles" 0 --> 8000
    bar [7296, 5568]
```

### GPU waiting time

```mermaid
xychart-beta
    title "GPU memory wait cycles"
    x-axis ["Global UMA", "Precise UMA"]
    y-axis "Wait cycles" 0 --> 1500
    bar [1056, 1296]
```

The CPU experienced a reduction of 1,728 waiting cycles.

The GPU experienced an increase of 240 waiting cycles.

Nevertheless, total execution time improved by 1,728 cycles.

This demonstrates an important architectural principle.

**Optimizing an individual processor's stall count does not necessarily optimize complete system execution.**

The CPU and GPU execute concurrently, so their waiting intervals can overlap.

Performance must be evaluated using the complete execution timeline.

---

# 24. Physical validation of the prediction model

The launch-interval model was evaluated using short hardware calibration measurements and separate target measurements.

The ten target predictions are presented below.

| Workload | Architecture | R | Predicted | Measured | Error |
|---|---|---:|---:|---:|---:|
| Mixed | Precise | 11 | 21,067 | 21,067 | 0 |
| Mixed | Precise | 12 | 22,983 | 22,983 | 0 |
| Mixed | DMA | 11 | 21,140 | 21,140 | 0 |
| Mixed | DMA | 12 | 22,592 | 22,592 | 0 |
| FIR | Precise | 13 | 36,279 | 36,279 | 0 |
| FIR | Precise | 22 | 61,943 | 61,943 | 0 |
| FIR | DMA | 13 | 36,904 | 36,904 | 0 |
| FIR | DMA | 22 | 59,500 | 59,500 | 0 |
| Matrix | Precise | 31 | 290,423 | 290,423 | 0 |
| Matrix | DMA | 31 | 267,616 | 267,616 | 0 |

```mermaid
xychart-beta
    title "Predicted and measured hardware execution"
    x-axis ["P11", "P12", "D11", "D12", "P13", "P22", "D13", "D22", "P31", "D31"]
    y-axis "Execution cycles" 0 --> 320000
    bar [21067, 22983, 21140, 22592, 36279, 61943, 36904, 59500, 290423, 267616]
    line [21067, 22983, 21140, 22592, 36279, 61943, 36904, 59500, 290423, 267616]
```

**Figure 45.** Predicted execution cycles shown as bars and physical hardware measurements shown as a line. Both coincide at every evaluated point.

The Mean Absolute Error is

\[
MAE=\frac{1}{n}
\sum_{i=1}^{n}
|\widehat T_i-T_i|
\]

For the ten evaluated predictions,

\[
\boxed{MAE=0\text{ cycles}}
\]

This establishes exact agreement between the model and the selected deterministic hardware measurements.

The workloads and target locations were informed by earlier RTL experiments. Further blind experiments are necessary to establish generalization to previously unseen computational schedules.

---

# 25. Application-level demonstration — Optical communication

After demonstrating the memory architecture through computational kernels, we investigated an application-level signal-processing problem.

The selected application was chromatic dispersion compensation in optical fiber communication.

## 25.1 What is chromatic dispersion?

An optical signal consists of frequency components that can propagate through optical fiber at different group velocities.

As the signal travels through the fiber, these components accumulate different delays.

The resulting pulse spreading can cause adjacent symbols to interfere with one another.

This phenomenon is known as chromatic dispersion.

```mermaid
flowchart LR

    TX["Transmitted QPSK Signal"]

    FIBER["800 km Simulated Optical Fiber"]

    DIST["Dispersed Signal"]

    FIR["512-Tap FIR Equalizer"]

    RX["Recovered Signal"]

    TX --> FIBER --> DIST --> FIR --> RX

    style TX fill:#dcfce7
    style DIST fill:#fee2e2
    style FIR fill:#dbeafe
    style RX fill:#dcfce7
```

**Figure 46.** Optical dispersion and digital compensation workflow.

## 25.2 FIR filtering

A Finite Impulse Response filter performs a weighted sum of input samples.

\[
y[n]=\sum_{k=0}^{N-1}h[k]x[n-k]
\]

For our application,

\[
N=512
\]

Both the coefficients and signal samples are complex numbers.

A complex multiplication can be decomposed into four real multiplications.

\[
(a+jb)(c+jd)
\]

\[
=(ac-bd)+j(ad+bc)
\]

This decomposition allows the architecture's real-valued computational lanes to perform the required operations.

## 25.3 Hardware mapping

```mermaid
flowchart TB

    INPUT["Complex Input Samples"]
    COEFF["Complex FIR Coefficients"]

    INPUT --> PACK["ARM Tile Preparation"]
    COEFF --> PACK

    PACK --> RR["Real × Real"]
    PACK --> II["Imaginary × Imaginary"]
    PACK --> RI["Real × Imaginary"]
    PACK --> IR["Imaginary × Real"]

    RR --> FPGA["RISC-V and SIMT GPU"]
    II --> FPGA
    RI --> FPGA
    IR --> FPGA

    FPGA --> PART["Integer Partial Results"]

    PART --> ARM["ARM Accumulation"]

    ARM --> REAL["Real Output<br/>RR − II"]
    ARM --> IMAG["Imaginary Output<br/>RI + IR"]

    REAL --> OUT["Recovered Complex Signal"]
    IMAG --> OUT

    style FPGA fill:#dcfce7
    style ARM fill:#dbeafe
```

**Figure 47.** Hardware-assisted complex FIR filtering.

The experimental workload uses

| Parameter | Value |
|---|---:|
| Modulation | QPSK |
| Symbol rate | 32 GBd |
| Simulated fiber length | 800 km |
| FIR taps | 512 |
| Complex output samples | 512 |
| FPGA batches per frame | 512 |
| GPU launches per frame | 2,048 |
| Real multiplications per frame | 1,048,576 |

The optical channel is simulated.

The computational measurements were obtained from the physical FPGA and ARM processor.

The ARM processor performs data preparation, accumulation and reconstruction. The programmable logic executes the tiled arithmetic kernels.

---

# 26. Optical application results

## 26.1 FPGA execution performance

| Architecture | Marker time | Full FPGA time | End-to-end time |
|---|---:|---:|---:|
| Global UMA | 14.536 ms | 63.258 ms | 300.293 ms |
| Serial DMA | 26.332 ms | 75.055 ms | 311.428 ms |
| Overlap DMA | 18.448 ms | 67.170 ms | 304.045 ms |

### Kernel execution time

```mermaid
xychart-beta
    title "Optical FIR marker execution time"
    x-axis ["UMA", "Serial DMA", "Overlap DMA"]
    y-axis "Time in milliseconds" 0 --> 30
    bar [14.536, 26.332, 18.448]
```

### Complete FPGA execution time

```mermaid
xychart-beta
    title "Complete FPGA execution time"
    x-axis ["UMA", "Serial DMA", "Overlap DMA"]
    y-axis "Time in milliseconds" 0 --> 85
    bar [63.258, 75.055, 67.170]
```

### End-to-end execution time

```mermaid
xychart-beta
    title "End-to-end optical frame latency"
    x-axis ["UMA", "Serial DMA", "Overlap DMA"]
    y-axis "Time in milliseconds" 0 --> 350
    bar [300.293, 311.428, 304.045]
```

There is a substantial difference between the performance improvement measured inside the FPGA and the improvement observed by the complete application.

UMA reduces marker execution time relative to overlapping DMA by approximately 21.2%.

However, end-to-end latency improves by only

\[
\frac{304.045-300.293}{304.045}\times100
\]

\[
\boxed{1.23\%}
\]

This result motivated further investigation.

---

## 26.2 Where is the execution time going?

The complete shared-memory frame requires approximately 300.293 ms.

The FPGA accounts for only 63.258 ms of this measurement.

The remaining time is approximately

\[
300.293-63.258=237.035\text{ ms}
\]

```mermaid
pie showData
    title UMA optical frame latency breakdown in milliseconds
    "GPU and firmware marker interval" : 14.536
    "Other FPGA execution" : 48.722
    "Host and inter-batch overhead" : 237.035
```

**Figure 48.** Approximate distribution of complete optical frame latency.

Approximately 78.9% of the measured frame latency occurs outside the FPGA execution interval.

This includes

- Python execution.
- Input data packing.
- AXI register writes.
- Hardware polling.
- Counter collection.
- Result readback.
- Complex output reconstruction.
- Inter-batch scheduling delays.

The precise contribution of each individual host activity was not isolated.

The measurement nevertheless demonstrates that reducing FPGA execution time alone cannot eliminate the dominant application overhead.

---

## 26.3 Optical throughput

| Architecture | Frames per second | Complex throughput |
|---|---:|---:|
| UMA | 3.330 | 1.705 kSa/s |
| Serial DMA | 3.211 | 1.644 kSa/s |
| Overlap DMA | 3.289 | 1.684 kSa/s |

```mermaid
xychart-beta
    title "End-to-end optical frame throughput"
    x-axis ["UMA", "Serial DMA", "Overlap DMA"]
    y-axis "Frames per second" 0 --> 4
    bar [3.330, 3.211, 3.289]
```

---

# 27. Comparing against an ARM-only implementation

An application-level hardware accelerator must also be evaluated against a software-only implementation.

Following reviewer feedback, we implemented the same optical FIR computation using NumPy directly on the KD240's ARM processor.

The fixed-point implementation uses four integer convolutions to reconstruct the complex output.

The ARM experiment consisted of five warmup executions and sixty timed executions per implementation.

## 27.1 Measured results

| Implementation | Median execution time |
|---|---:|
| ARM NumPy floating point | 1.775 ms |
| ARM NumPy fixed point | 5.314 ms |
| FPGA UMA with PYNQ | 300.293 ms |
| FPGA overlapping DMA with PYNQ | 304.045 ms |
| FPGA serial DMA with PYNQ | 311.428 ms |

```mermaid
xychart-beta
    title "ARM and FPGA application-level comparison"
    x-axis ["ARM Float", "ARM Fixed", "FPGA UMA", "FPGA Overlap", "FPGA Serial"]
    y-axis "Median frame latency in milliseconds" 0 --> 350
    bar [1.775, 5.314, 300.293, 304.045, 311.428]
```

The fixed-point ARM implementation produced the same integer-output SHA-256 digest as the FPGA implementation.

Nevertheless, the FPGA-assisted UMA execution path took approximately

\[
\frac{300.293}{5.314}
\]

\[
\boxed{56.5\times}
\]

as long as fixed-point ARM execution.

The floating-point implementation uses a different numerical representation and provides an additional comparison point.

## 27.2 Why was the ARM processor faster?

There are several important architectural reasons to investigate.

### Fine-grained hardware invocation

One optical frame requires 512 separate hardware batches.

Each batch requires communication between software and hardware.

### AXI4-Lite communication

The current implementation accesses the hardware through individual memory-mapped transactions.

### Host-side accumulation

The complete 512-tap complex filtering operation is distributed between the ARM processor and programmable logic.

### Optimized software execution

NumPy executes convolution through compiled numerical routines and avoids the repeated FPGA invocation and readback workflow.

### Measurement boundaries

The reported CPU timings measure repeated computation on prepared inputs. The FPGA end-to-end measurements include host packing and hardware communication.

The experiments were conducted in separate measurement sessions.

The result provides a valuable engineering lesson.

**A processor can execute a computational kernel efficiently while the complete accelerator system remains slower than a software implementation.**

The present optical demonstrator establishes functional hardware integration and enables architectural comparison. It does not establish an application-level acceleration advantage over ARM NumPy.

---

# 28. Verification methodology

Verification was performed at multiple levels throughout the project.

```mermaid
flowchart TB

    A["Software Golden Model"]

    B["Module-Level RTL Verification"]

    C["Integrated CPU-GPU Simulation"]

    D["UVM System Verification"]

    E["Cross-Simulator Verification"]

    F["Post-Synthesis Verification"]

    G["Post-Route Timing Simulation"]

    H["AXI Interface Verification"]

    I["Physical KD240 Verification"]

    J["Independent Result Audit"]

    A --> B --> C --> D --> E --> F --> G --> H --> I --> J

    style A fill:#dbeafe
    style D fill:#fef3c7
    style G fill:#ede9fe
    style I fill:#dcfce7
    style J fill:#bbf7d0
```

**Figure 49.** Verification hierarchy used throughout the project. Different experiment generations received different combinations of these checks.

## 28.1 Module-level verification

Individual modules were tested before complete system integration.

| Module | Verification objective |
|---|---|
| CPU ALU | Arithmetic and logical correctness |
| Pipeline | Instruction execution and data dependencies |
| Hazard unit | Forwarding, stalls and flushes |
| Register file | Read and write behavior |
| Warp scheduler | Warp selection and completion |
| Memory scheduler | Coalescing and lane mapping |
| Shared SRAM | Arbitration and memory ordering |
| DMA controller | Transfers, backpressure and invalid descriptors |
| AXI wrapper | Register access and transaction handling |

## 28.2 Golden reference verification

Python reference models independently calculate expected outputs.

```mermaid
flowchart LR

    INPUT["Identical Input Data"]

    INPUT --> PY["Python Reference Model"]
    INPUT --> HW["Hardware Execution"]

    PY --> EXPECT["Expected Results"]
    HW --> OBS["Observed Results"]

    EXPECT --> CHECK["Word-by-Word Comparison"]
    OBS --> CHECK

    CHECK -->|"Equal"| PASS["PASS"]
    CHECK -->|"Mismatch"| FAIL["FAIL"]

    style PASS fill:#dcfce7
    style FAIL fill:#fee2e2
```

**Figure 50.** Independent functional verification.

The dependent-workload simulation also checks intermediate GPU results rather than waiting exclusively for the final output.

This helps identify incorrect intermediate computations that might otherwise produce a coincidentally correct final result.

---

## 28.3 UVM verification

A Universal Verification Methodology environment was developed to verify the integrated system.

```mermaid
flowchart TB

    TEST["UVM Test"]

    ENV["UVM Environment"]

    DRIVER["Reset Driver"]
    MON["Passive Monitor"]
    SCORE["Scoreboard"]
    REF["Expected Result Model"]

    DUT["CPU-GPU System Under Test"]

    TEST --> ENV

    ENV --> DRIVER
    ENV --> MON
    ENV --> SCORE

    DRIVER --> DUT
    DUT --> MON

    MON --> SCORE
    REF --> SCORE

    SCORE --> RESULT["Verification Report"]

    style DUT fill:#dbeafe
    style SCORE fill:#fef3c7
    style RESULT fill:#dcfce7
```

**Figure 51.** Simplified UVM verification environment.

The CPU firmware generates actual system transactions.

The passive monitor observes memory operations, launches and completion events.

The scoreboard compares observed activity against the expected behavior.

The original system-level UVM regression included

- Six positive test cases.
- Twelve completed GPU launches.
- 192 verified output words.
- Reset during GPU activity.
- A negative-control test using an incorrect kernel.

These tests helped establish functional integration for the exercised programs.

---

## 28.4 Negative testing

A verification system should be capable of detecting deliberately introduced errors.

We therefore performed negative tests involving

- Incorrect expected output words.
- Invalid DMA descriptors.
- Requests issued during busy states.
- Incorrect firmware identifiers.
- Corrupted counter values.
- Incorrect completion sequences.
- Invalid output digests.

The offline board-driver verification passed 44 nominal cases and detected 176 deliberately corrupted cases.

A separate notebook replay also detected five injected faults.

## 28.5 Cross-simulator verification

Selected test cases were independently executed using Icarus Verilog after being evaluated using Verilator.

Five selected replays reproduced all 21 reported RTL counters.

This helped reduce dependence on the behavior of a single simulator.

## 28.6 Post-route verification

Static timing analysis determines whether implemented paths satisfy timing requirements.

Post-route timing simulation additionally evaluates circuit behavior with annotated implementation delays.

Earlier timing experiments identified reset-related pulse-width and readback problems that were not apparent from ordinary RTL simulation.

Corrections involved changes to reset inference, register implementation and placement strategy.

This experience demonstrated the importance of verifying both logical functionality and timing-dependent behavior.

## 28.7 Physical hardware verification

The physical KD240 experiments additionally checked

- FPGA configuration identity.
- Firmware bank selection.
- Architecture identity.
- Actual clock frequency.
- Batch completion sequence.
- Performance counters.
- All 512 output words per batch.
- SHA-256 output digests.
- Cross-configuration timing predictions.

Together, these checks provide evidence that the measured results correspond to the intended hardware configuration.

---

# 29. Consolidated experimental results

## 29.1 Overall project achievements

| Category | Result |
|---|---|
| Custom processor | Five-stage RISC-V CPU |
| Custom accelerator | Four-warp, 16-lane SIMT GPU |
| Shared memory | 16 KiB, 16 banks |
| Memory organizations | CPU-only, global, precise, CPU-copy, serial DMA, overlapping DMA |
| Dependent workload simulations | 7,928 |
| GPU output words checked in RTL | 73,604,288 |
| CPU readbacks checked in RTL | 3,203,200 |
| Research FPGA overlays | 11 |
| Target clock | 100 MHz |
| Successful routed configurations | 11/11 |
| Physical measurement combinations | 44 |
| Hardware measurement batches | 1,320 |
| Physical output words verified | 675,840 |
| Physical output mismatches | 0 |
| Selected hardware predictions | 10/10 exact |
| Adjacent crossover boundaries confirmed | 3 |
| Calibration reduction versus least squares | 63.4% |
| Optical FIR demonstration | 512-tap complex equalization |
| ARM fixed-point comparison | 56.5× lower latency than the current UMA notebook path |

## 29.2 The most important architectural discoveries

### Discovery 1 — Shared memory eliminates explicit transfer overhead

For the original four-job FIR workload, UMA reduced execution cycles by 44.8% compared with serial DMA.

### Discovery 2 — Overlapping DMA is a necessary baseline

The overlapping DMA architecture improved substantially upon serial DMA, reducing the apparent benefit of shared memory.

### Discovery 3 — Memory reuse can reverse the winning architecture

As the number of resident GPU launches increases, private accelerator memory can recover the initial transfer cost through lower recurring contention.

### Discovery 4 — Arbitration policy matters

Precise bank-aware arbitration reduced the mixed-workload execution time by approximately 6.99% at eleven launches compared with global arbitration.

This improvement reversed the preferred memory organization.

### Discovery 5 — Short execution traces can predict longer executions

The resident interval estimator reproduced the measured optimum across the 768 fixed-demand RTL decisions while requiring substantially fewer calibration cycles than least squares.

### Discovery 6 — Periodic workloads require phase information

A recurring execution model must account for changes in CPU activity and final-buffer identity.

### Discovery 7 — Unexpected demand changes limit prediction accuracy

The model missed 54 of 192 decisions when CPU demand changed unexpectedly outside the calibration interval.

### Discovery 8 — Kernel performance and application performance are different

The optical demonstration showed that host-side overhead can dominate complete execution time even when the FPGA kernel is efficient.

---

# 30. Limitations and future improvements

Although the implemented system demonstrates successful CPU–GPU integration and physical hardware execution, several limitations remain.

## 30.1 Increasing application-level performance

The current PYNQ implementation performs numerous small memory-mapped transactions.

A future implementation could introduce bulk data movement and hardware-side accumulation.

```mermaid
flowchart TB

    subgraph CURRENT["Current Implementation"]
        PY["Python"]
        MMIO["Repeated AXI4-Lite Transfers"]
        A["Small Hardware Batches"]
        HOST["ARM Accumulation"]

        PY --> MMIO --> A --> HOST
    end

    subgraph FUTURE["Proposed Future Implementation"]
        APP["Application"]
        DDR["DDR Input Buffer"]
        DMA["Bulk AXI DMA"]
        BUF["On-Chip Streaming Buffers"]
        GPU["Resident GPU Execution"]
        ACC["Hardware Accumulation"]
        OUT["Output Buffer"]

        APP --> DDR --> DMA --> BUF
        BUF --> GPU --> ACC --> OUT
    end

    CURRENT --> FUTURE

    style CURRENT fill:#fee2e2
    style FUTURE fill:#dcfce7
```

**Figure 52.** Proposed future bulk-transfer architecture. This design has not yet been implemented or measured.

The objective would be to reduce the number of host interactions and keep intermediate data within the FPGA.

## 30.2 Measuring performance-counter overhead

The eleven research overlays contain two complete systems and multiple performance counters.

Future experiments should independently implement

- Global UMA without monitoring.
- Global UMA with monitoring.
- Precise UMA without monitoring.
- Precise UMA with monitoring.
- Overlapping DMA without monitoring.
- Overlapping DMA with monitoring.

This would quantify the actual resource and timing cost of the proposed measurement technique.

## 30.3 Evaluating unseen workloads

The current hardware predictions were obtained using workloads previously explored through RTL.

A stronger evaluation should reserve complete workload families for testing before model development.

Possible extensions include

- Irregular memory accesses.
- Data-dependent execution.
- Nonperiodic CPU workloads.
- Variable memory latency.
- Different GPU lane counts.
- Different numbers of SRAM banks.
- Different matrix dimensions.

## 30.4 Improving arithmetic verification

Separate arithmetic investigations identified corner cases involving signed CPU comparisons and the full-width standalone Booth multiplier.

The integrated GPU uses low-product arithmetic for its active multiplication instruction.

Nevertheless, broader processor correctness claims require dedicated boundary-value testing and verification of the remaining arithmetic paths.

## 30.5 Revalidating subsequent RTL revisions

Following the physical measurements, the design was refactored to improve separation between the main processor architecture and board-specific experiment logic.

The revised wrappers passed RTL and automated regression checks.

A complete Vivado rebuild and physical measurement campaign is still required before attributing the existing hardware measurements to that updated source revision.

---

# 31. Conclusion

This project began with a relatively simple objective of connecting a custom RISC-V processor and a SIMT GPU through shared memory.

During development, that objective evolved into a broader investigation of memory organization, computational reuse, processor interference and architectural performance prediction.

We implemented a complete heterogeneous computing system in Verilog and SystemVerilog, incorporating a five-stage RISC-V processor, a sixteen-lane GPU, a banked SRAM subsystem, hardware DMA, configurable arbitration and performance monitoring.

The architecture was verified through RTL simulation, UVM verification, independent software models, post-route timing analysis and physical execution on the AMD Kria KD240.

The results demonstrate that shared memory can provide a considerable advantage when explicit data transfers represent a significant portion of execution time.

However, overlapping DMA and repeated accelerator execution can substantially reduce that advantage.

Under sufficient data reuse, private memory can become the faster architecture.

We also demonstrated that memory arbitration can change the architectural winner, even when the underlying computational workload remains unchanged.

The proposed resident launch interval model provides a mechanism for estimating longer execution times using short calibration runs. Across the evaluated deterministic workloads, the approach reduced calibration effort while preserving architectural selection accuracy under stable execution conditions.

The physical FPGA experiments reproduced the selected crossover boundaries and ten individual timing predictions exactly.

The optical communication demonstration provided an equally valuable observation. Improving execution inside an accelerator does not guarantee an improvement in complete application performance. Hardware communication, software scheduling and data preparation must be considered alongside computational efficiency.

Ultimately, the most important conclusion of this project is that **the choice between shared memory and private accelerator memory should depend on the behavior of the workload, the memory-access schedule, and the cost of communication.**

Understanding those relationships allows computer architects to make better design decisions before committing to increasingly complex hardware implementations.

---

# Project resources

The engineering implementation and experimental evidence are available in the following repository.

- [Unified Memory Architecture — GitHub](https://github.com/dragonlord1129/Unified-memory-architecture)
- [Complete RTL source](https://github.com/dragonlord1129/Unified-memory-architecture/tree/d147bfc/rtl)
- [Architecture walkthrough and diagrams](https://github.com/dragonlord1129/Unified-memory-architecture/tree/d147bfc/report/architecture)
- [RTL module reference](https://github.com/dragonlord1129/Unified-memory-architecture/blob/d147bfc/docs/modules.md)
- [Vivado implementation measurements](https://github.com/dragonlord1129/Unified-memory-architecture/tree/d147bfc/results/cal/vivado)
- [Physical KD240 measurements](https://github.com/dragonlord1129/Unified-memory-architecture/tree/d147bfc/results/cal/kd240)
- [Resident launch experiment source](https://github.com/dragonlord1129/Unified-memory-architecture/tree/d147bfc/research/cal)
- [PYNQ optical demonstration](https://github.com/dragonlord1129/Unified-memory-architecture/tree/d147bfc/fpga/pynq/study)
- [ARM-only baseline](https://github.com/dragonlord1129/Unified-memory-architecture/blob/d147bfc/fpga/pynq/arm_baseline.py)

---

**My recommendation before publishing on Medium:** Because you intend to submit the resident-interval research to IEEE CAL, I would consider publishing this as a three-part engineering series.

| Part | Suggested title |
|---|---|
| Part 1 | Building My Own RISC-V CPU and SIMT GPU with Unified Memory |
| Part 2 | From Verilog to Silicon — Implementing a CPU–GPU Architecture on the Kria KD240 |
| Part 3 | When Does DMA Beat Shared Memory? Lessons from 7,928 Simulations and 1,320 FPGA Experiments |

I would reserve the detailed estimator derivation, complete prediction methodology and central research findings in Part 3 until you have checked the intended journal's prior-publication requirements. The engineering walkthrough and hardware development story can stand independently as a substantial educational article.
