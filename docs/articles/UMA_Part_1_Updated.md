# Building a RISC-V CPU and SIMT GPU with Unified Memory on an FPGA

## Part 1 — Understanding the Architecture

**Bibhav Jha, Saurab Poudel, Prabhat Chaulagain, Prachun Shrestha and Surendra Shrestha**

---

# Abstract

Modern computing systems increasingly rely on heterogeneous architectures that combine general-purpose processors with specialized accelerators. Although accelerators provide significant computational parallelism, transferring data between processors and accelerators can introduce considerable performance overhead.

In this project, we designed and implemented a Unified Memory Architecture (UMA) integrating a custom five-stage pipelined RISC-V CPU and a 16-lane Single Instruction Multiple Thread (SIMT) GPU. Both processors communicate through a shared, banked, 16 KiB on-chip SRAM subsystem.

The complete architecture was developed using Verilog and SystemVerilog, simulated using multiple verification environments, implemented using AMD Vivado, and physically evaluated on the AMD Kria KD240 FPGA development board using PYNQ.

The project eventually evolved into a comparative investigation of shared memory, separate memory, Direct Memory Access (DMA), memory arbitration, computational reuse, and memory contention.

The original dependent-workload study covered 7,928 RTL simulations. Its eleven FPGA configurations passed timing at 100 MHz and checked 675,840 output words across 1,320 KD240 batches. We then froze a set of predictions before running 2,016 longer simulations on two new workloads. The interval method picked a fastest memory organization in every fixed-demand case. Under irregular CPU demand, a simple least-squares fit made fewer wrong choices.

All eleven refactored configurations and a twelfth control image met the 100 MHz timing target. The KD240 verified 737,280 output words across 1,440 batches on all twelve images without a mismatch. We reproduced the three crossover points and all ten selected cycle predictions. These repeat measurements are separate from the blind RTL tests.

We also compared the refactored mixed-workload design with the interval counters enabled and disabled. The counters added 123 lookup tables and 146 flip-flops in the mixed-workload dual image. Both versions produced the same results in the same number of execution cycles.

This first part focuses on the motivation behind the project, the underlying architecture, the individual hardware modules, and how the CPU and GPU cooperate to execute a computation.

---

# 1. Introduction

## 1.1 Why did we build this architecture?

A CPU and a GPU approach computation differently.

A CPU is designed to execute sequences of instructions, handle branches, manage dependencies, perform arithmetic operations, and coordinate system activities.

A GPU is designed to perform similar operations across multiple independent data elements simultaneously.

Consider two arrays containing sixteen elements.

```text
A = [1, 2, 3, 4, ..., 16]

B = [2, 4, 6, 8, ..., 32]

C = A + B
```

A conventional scalar processor might execute the following operation.

```c
for (int i = 0; i < 16; i++) {
    C[i] = A[i] + B[i];
}
```

Each iteration involves several operations.

- Fetching instructions.
- Loading the first operand.
- Loading the second operand.
- Performing addition.
- Storing the result.
- Updating the loop counter.
- Evaluating the loop condition.

A scalar CPU performs these operations over successive instructions.

A sixteen-lane GPU can distribute the sixteen additions across sixteen computational lanes.

```mermaid
flowchart TB
    A["Input Array A"]
    B["Input Array B"]

    A --> DEC
    B --> DEC

    DEC["GPU Instruction Decoder"]

    subgraph GPU["16-Lane Parallel Execution"]
        L0["Lane 0<br/>1 + 2"]
        L1["Lane 1<br/>2 + 4"]
        L2["Lane 2<br/>3 + 6"]
        LN["..."]
        L15["Lane 15<br/>16 + 32"]
    end

    DEC --> L0
    DEC --> L1
    DEC --> L2
    DEC --> LN
    DEC --> L15

    L0 --> C
    L1 --> C
    L2 --> C
    LN --> C
    L15 --> C

    C["Output Array C<br/>3, 6, 9, ..., 48"]

    style GPU fill:#dbeafe,stroke:#2563eb
    style DEC fill:#fef3c7,stroke:#d97706
    style C fill:#dcfce7,stroke:#16a34a
```

**Figure 1.** Data-parallel execution using sixteen computational lanes.

Ideally, sixteen additions can be performed through a single parallel arithmetic instruction.

However, arithmetic is only one part of the complete computation.

The GPU must also receive its instructions, access input data, schedule execution, store results, and communicate completion to the CPU.

This introduces an important architectural question.

**What happens when moving the data to the GPU takes longer than performing the computation itself?**

That question became the foundation of our project.

---

# 2. Problem statement

## 2.1 The conventional discrete-memory architecture

In a conventional discrete-memory architecture, the CPU and GPU maintain separate physical data memories.

The CPU prepares input data in its own memory. Before the GPU can process that data, it must be transferred into accelerator memory.

After computation, the results must be transferred back.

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

A DMA controller allows data to be transferred between memories without requiring the CPU to execute a load and store instruction for every transferred word.

Nevertheless, the transfer itself consumes time, memory bandwidth and hardware resources.

### Execution workflow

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
    GPU->>GPU: Perform computation
    GPU->>GM: Store results
    GPU-->>CPU: Execution complete

    CPU->>DMA: Request download
    DMA->>GM: Read results
    DMA->>HM: Write results
    DMA-->>CPU: Download complete
    CPU->>HM: Verify results
```

**Figure 3.** Execution workflow of a separate-memory accelerator.

For a simplified serial implementation, the total execution time can be expressed as

\[
\begin{aligned}
T_{\mathrm{DMA}} ={}&
T_{\mathrm{setup}}+
T_{\mathrm{upload}}\\
&+T_{\mathrm{compute}}+
T_{\mathrm{download}}+
T_{\mathrm{sync}}
\end{aligned}
\]

Where the individual terms represent the following operations.

| Term | Meaning |
|---|---|
| \(T_{\mathrm{setup}}\) | Time required to configure the computation |
| \(T_{\mathrm{upload}}\) | Time required to transfer input data |
| \(T_{\mathrm{compute}}\) | GPU computation time |
| \(T_{\mathrm{download}}\) | Time required to transfer results |
| \(T_{\mathrm{sync}}\) | Synchronization and completion overhead |

For computationally intensive applications, transfer time may represent a relatively small fraction of execution time.

For short computational kernels, it can dominate the entire operation.

---

## 2.2 Our proposed Unified Memory Architecture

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

The CPU writes input data into shared SRAM.

The GPU reads those same memory locations, performs its computation, and writes the results back into shared SRAM.

The CPU subsequently reads the results directly.

This eliminates explicit input and output copies between the custom CPU and GPU.

The execution workflow becomes considerably simpler.

```mermaid
sequenceDiagram
    participant CPU as RISC-V CPU
    participant MEM as Shared SRAM
    participant GPU as SIMT GPU

    CPU->>MEM: Initialize input data
    CPU->>GPU: Start computation

    GPU->>MEM: Request input data
    MEM-->>GPU: Return operands

    GPU->>GPU: Perform parallel computation

    GPU->>MEM: Store results
    GPU-->>CPU: Signal completion

    CPU->>MEM: Read results
    MEM-->>CPU: Return output data
    CPU->>CPU: Verify results
```

**Figure 5.** Execution workflow using unified memory.

The simplified execution time becomes

\[
\begin{aligned}
T_{\mathrm{UMA}} ={}&
T_{\mathrm{setup}}+
T_{\mathrm{compute}}\\
&+T_{\mathrm{contention}}+
T_{\mathrm{sync}}
\end{aligned}
\]

The explicit data-transfer overhead has been eliminated from this execution path.

However, we have introduced another problem.

### Memory contention

What happens when the CPU and GPU request access to the same memory resource simultaneously?

```mermaid
flowchart TB
    CPU["CPU Memory Request"]
    GPU["GPU Memory Request"]

    CPU --> ARB
    GPU --> ARB

    ARB{"Can both requests<br/>be served?"}

    ARB -->|"Yes"| BOTH["Serve Both"]
    ARB -->|"No"| SELECT["Select One Request"]

    SELECT --> GRANT["Grant Memory Access"]
    SELECT --> WAIT["Other Processor Waits"]

    BOTH --> MEM["Shared SRAM"]
    GRANT --> MEM
    WAIT -.-> ARB

    style CPU fill:#dbeafe,stroke:#2563eb
    style GPU fill:#dcfce7,stroke:#16a34a
    style ARB fill:#fef3c7,stroke:#d97706
    style WAIT fill:#fee2e2,stroke:#dc2626
    style MEM fill:#ede9fe,stroke:#7c3aed
```

**Figure 6.** Memory contention between the CPU and GPU.

When both processors require the same unavailable physical memory resource, one processor must wait.

This creates a fundamental architectural trade-off.

| Shared memory | Separate memory |
|---|---|
| Eliminates explicit CPU–GPU copies | Requires data transfers |
| Flexible shared capacity | Dedicated memory capacity |
| Potential CPU–GPU contention | Independent access after transfers |
| Requires memory arbitration | Requires transfer coordination |
| Can benefit short workloads | Can benefit repeated computation |
| Data is immediately accessible to both processors after synchronization | Accelerator data can remain resident between computations |

An important distinction is that our implementation uses explicitly managed, shared physical SRAM. It does not implement virtual memory, automatic page migration or hardware cache coherence.

---

## 2.3 Research questions

As the project developed, our investigation expanded into five primary questions.

1. How much execution time can shared memory save compared with explicit DMA transfers?
2. How significantly does concurrent CPU activity affect GPU execution?
3. Can bank-aware arbitration reduce CPU–GPU contention?
4. At what point does repeated computation make separate accelerator memory preferable?
5. Can that architectural crossover be predicted without executing every possible workload configuration?

Answering these questions required us to build a complete CPU–GPU system and several alternative memory organizations.

---

# 3. Overall system architecture

The architecture was developed by integrating three independently designed hardware components.

- A custom five-stage pipelined RISC-V CPU.
- A custom sixteen-lane SIMT GPU.
- A shared, sixteen-bank SRAM subsystem.

The processors maintain independent instruction memories while sharing the data-memory subsystem.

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
        HAZ["Hazard and Forwarding Unit"]

        CIM --> IF
        IF --> ID
        ID --> EX
        EX --> MEM
        MEM --> WB
        WB --> ID

        HAZ -.-> IF
        HAZ -.-> ID
        HAZ -.-> EX
    end

    subgraph CONTROL["System Control"]
        DEC["Address Decoder"]
        START["GPU Start Register"]
        STATUS["GPU Status Register"]
    end

    subgraph GPU_SYSTEM["SIMT GPU"]
        GIM["GPU Instruction Memory"]
        WS["Warp Scheduler"]
        GD["Instruction Decoder"]
        RF["SIMT Register File"]
        ALU["16-Lane SIMT ALU"]
        MS["Memory Scheduler"]

        WS --> GIM
        GIM --> GD
        GD --> RF
        RF --> ALU
        ALU --> MS
        MS --> RF
    end

    subgraph MEMORY["Unified Memory Subsystem"]
        ARB["Memory Arbiter"]
        SRAM["16-Bank Shared SRAM<br/>16 KiB"]

        ARB <--> SRAM
    end

    MEM <--> DEC

    DEC --> START
    START --> WS

    WS --> STATUS
    STATUS --> DEC

    DEC <-->|"CPU requests"| ARB
    MS <-->|"GPU requests"| ARB

    CLK -.-> IF
    CLK -.-> WS
    CLK -.-> ARB

    style CPU_SYSTEM fill:#dbeafe,stroke:#2563eb
    style GPU_SYSTEM fill:#dcfce7,stroke:#16a34a
    style MEMORY fill:#ede9fe,stroke:#7c3aed
    style CONTROL fill:#fef3c7,stroke:#d97706
```

**Figure 7.** Overall architecture of the integrated RISC-V CPU–SIMT GPU system. The diagram summarizes the major functional connections.

The CPU acts as the system controller.

The GPU acts as a programmable parallel accelerator.

The memory subsystem provides a common location for data exchange between the two processors.

---

## 3.2 Architectural specifications

| Parameter | Specification |
|---|---|
| CPU architecture | 32-bit RISC-V, RV32I subset |
| CPU pipeline | Five stages |
| CPU register width | 32 bits |
| CPU architectural registers | 32 |
| GPU architecture | SIMT |
| GPU execution lanes | 16 |
| GPU warps | 4 |
| Threads per warp | 16 |
| Logical thread contexts | 64 |
| SRAM word width | 32 bits |
| GPU registers and arithmetic | 16 bits per lane, 16 registers per thread |
| Shared memory capacity | 16 KiB |
| Total memory words | 4,096 |
| Number of memory banks | 16 |
| Words per bank | 256 |
| GPU memory line width | 512 bits |
| GPU memory line size | 64 bytes |
| CPU addressing | Byte addressed |
| GPU data addressing | Word indexed |
| Instruction memories | Independent |
| Data memory | Shared |
| Hardware description languages | Verilog and SystemVerilog |
| FPGA development board | AMD Kria KD240 |
| Target FPGA frequency | 100 MHz |

The architecture follows a modified Harvard-style organization, where instruction storage is separate from data storage.

The CPU and GPU execute different programs but operate on common data.

---

# 4. The RISC-V CPU

The CPU is responsible for coordinating the entire system.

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
    ID["ID<br/>Instruction Decode"]
    EX["EX<br/>Execute"]
    MEM["MEM<br/>Memory Access"]
    WB["WB<br/>Write Back"]

    IF --> ID --> EX --> MEM --> WB

    WB -.->|"Register writeback"| ID
    MEM -.->|"Forwarding"| EX
    WB -.->|"Forwarding"| EX

    style IF fill:#dbeafe,stroke:#2563eb
    style ID fill:#dcfce7,stroke:#16a34a
    style EX fill:#fef3c7,stroke:#d97706
    style MEM fill:#ede9fe,stroke:#7c3aed
    style WB fill:#fee2e2,stroke:#dc2626
```

**Figure 8.** Five-stage pipelined RISC-V CPU with forwarding paths.

Pipeline registers separate adjacent stages and hold the information required by the next stage.

```mermaid
flowchart LR
    IF["IF"] --> R1["IF/ID"]
    R1 --> ID["ID"]
    ID --> R2["ID/EX"]
    R2 --> EX["EX"]
    EX --> R3["EX/MEM"]
    R3 --> MEM["MEM"]
    MEM --> R4["MEM/WB"]
    R4 --> WB["WB"]

    style R1 fill:#e2e8f0
    style R2 fill:#e2e8f0
    style R3 fill:#e2e8f0
    style R4 fill:#e2e8f0
```

**Figure 9.** Pipeline stages and their intermediate registers.

### Stage 1 — Instruction Fetch (IF)

The instruction-fetch stage retrieves instructions from CPU instruction memory.

The Program Counter (PC) stores the address of the current instruction.

For ordinary sequential execution using 32-bit instructions,

\[
PC_{\mathrm{next}}=PC+4
\]

For a taken branch or jump, the next program counter is selected from the calculated target address.

```mermaid
flowchart LR
    PC["Program Counter"]

    PC --> IM["Instruction Memory"]
    PC --> ADD["PC + 4"]

    ADD --> MUX{"Next PC Selection"}
    BR["Branch or Jump Target"] --> MUX

    MUX --> PC

    IM --> REG["IF/ID Register"]

    style PC fill:#dbeafe
    style IM fill:#ede9fe
    style MUX fill:#fef3c7
```

**Figure 10.** Instruction-fetch stage.

### Stage 2 — Instruction Decode (ID)

The instruction-decode stage interprets the fetched instruction.

It identifies the operation, source registers, destination register and immediate values.

Consider the instruction

```asm
add x5, x1, x2
```

This instruction performs

\[
x_5=x_1+x_2
\]

The decoder identifies the following fields.

| Field | Value |
|---|---|
| Operation | ADD |
| Source register 1 | x1 |
| Source register 2 | x2 |
| Destination register | x5 |
| Register write enable | Enabled |
| Memory write enable | Disabled |

```mermaid
flowchart TB
    INS["32-bit Instruction"]

    INS --> CTRL["Control Unit"]
    INS --> RF["Register File"]
    INS --> IMM["Immediate Generator"]

    CTRL --> REG["ID/EX Pipeline Register"]
    RF --> REG
    IMM --> REG

    style INS fill:#dbeafe
    style CTRL fill:#fef3c7
    style RF fill:#dcfce7
    style IMM fill:#ede9fe
```

**Figure 11.** Instruction decoding and operand selection.

### Stage 3 — Execute (EX)

The execution stage contains the CPU Arithmetic Logic Unit (ALU).

It performs operations such as

- Addition and subtraction.
- Logical operations.
- Comparisons.
- Shift operations.
- Memory address calculation.
- Branch evaluation.

Consider a load instruction.

```asm
lw x5, 16(x1)
```

The ALU calculates the effective memory address.

\[
Address=x_1+16
\]

The calculated address is forwarded to the memory-access stage.

### Stage 4 — Memory Access (MEM)

The memory-access stage handles load and store operations.

For a load instruction, the CPU requests data from memory.

For a store instruction, the CPU supplies an address, write data and write control signals.

In our integrated architecture, this stage must also handle memory contention.

```mermaid
flowchart TD
    A["Memory Stage"]
    A --> B{"Load or Store?"}

    B -->|"No"| WB["Continue to Write Back"]
    B -->|"Yes"| REQ["Generate Memory Request"]

    REQ --> CHECK{"Request Accepted?"}

    CHECK -->|"No"| STALL["Stall Pipeline"]
    STALL --> CHECK

    CHECK -->|"Yes"| TYPE{"Load?"}

    TYPE -->|"Yes"| RESP["Wait for Read Response"]
    TYPE -->|"No"| WB

    RESP --> WB

    style STALL fill:#fee2e2
    style CHECK fill:#fef3c7
    style WB fill:#dcfce7
```

**Figure 12.** Simplified CPU memory-access workflow under backpressure.

If the memory controller cannot accept a request, the CPU must retain the request and prevent incorrect pipeline advancement.

### Stage 5 — Write Back (WB)

The final stage selects the completed instruction result and writes it into the destination register.

Depending on the instruction, the writeback value may be an ALU result, memory data or a return address.

```mermaid
flowchart LR
    ALU["ALU Result"] --> MUX
    MEM["Memory Read Data"] --> MUX
    PC["Return Address"] --> MUX

    MUX{"Result Selection"} --> RF["CPU Register File"]

    style MUX fill:#fef3c7
    style RF fill:#dcfce7
```

**Figure 13.** CPU writeback data selection.

---

## 4.2 Understanding pipelined execution

Consider the following independent instructions.

```asm
add x1, x2, x3
sub x4, x5, x6
and x7, x8, x9
or  x10, x11, x12
```

In an ideal five-stage pipeline, their execution overlaps.

| Instruction | Cycle 1 | Cycle 2 | Cycle 3 | Cycle 4 | Cycle 5 | Cycle 6 | Cycle 7 | Cycle 8 |
|---|---|---|---|---|---|---|---|---|
| ADD | IF | ID | EX | MEM | WB | | | |
| SUB | | IF | ID | EX | MEM | WB | | |
| AND | | | IF | ID | EX | MEM | WB | |
| OR | | | | IF | ID | EX | MEM | WB |

Without pipelining, assuming each instruction occupies five sequential stages, four instructions would require twenty cycles.

With ideal pipelining,

\[
Cycles=N+K-1
\]

Where \(N\) is the number of instructions and \(K\) is the number of pipeline stages.

\[
Cycles=4+5-1=8
\]

The ideal speedup for this example is

\[
Speedup=\frac{20}{8}=2.5
\]

Real execution also includes data dependencies, memory stalls and control-flow changes.

---

## 4.3 Pipeline hazards

Consider the following instructions.

```asm
add x5, x1, x2
sub x6, x5, x3
```

The second instruction requires the result produced by the first instruction.

However, the ADD instruction may still be moving through the pipeline when SUB requires the value of `x5`.

This is called a Read After Write (RAW) data hazard.

### Data forwarding

Instead of waiting for the first instruction to complete writeback, the processor can forward an available result directly to the execution stage.

```mermaid
flowchart LR
    RF["Register File"] --> MUX["Operand Selection"]

    MUX --> ALU["ALU"]

    ALU --> EXMEM["EX/MEM Register"]
    EXMEM --> MEMWB["MEM/WB Register"]

    EXMEM -.->|"Forward ALU result"| MUX
    MEMWB -.->|"Forward completed result"| MUX

    MEMWB --> RF

    style MUX fill:#fef3c7
    style ALU fill:#dcfce7
    style EXMEM fill:#dbeafe
    style MEMWB fill:#ede9fe
```

**Figure 14.** Data forwarding between CPU pipeline stages.

The hazard unit determines whether an operand should come from the register file or a subsequent pipeline stage.

When forwarding cannot resolve a dependency, the pipeline must stall.

The hazard unit also coordinates pipeline flushing when control flow changes and the processor has fetched instructions from an incorrect path.

---

## 4.4 CPU module summary

| Module | Responsibility |
|---|---|
| `pipeline_top` | Integrates the complete CPU pipeline |
| `fetch_cycle` | Controls instruction fetching |
| `PC` | Stores the current program counter |
| `pc_adder` | Performs program-counter arithmetic |
| `cpu_instruction_memory` | Stores CPU firmware |
| `decode_cycle` | Decodes instructions and reads operands |
| `registerFile` | Stores architectural register values |
| `control_unit` | Generates instruction control signals |
| `sign_extend` | Generates extended immediate operands |
| `execute_cycle` | Coordinates execution-stage operations |
| `cpu_alu` | Performs CPU arithmetic and logical operations |
| `hazard_unit` | Controls forwarding, stalls and flushes |
| `memory_cycle` | Handles memory-stage operations |
| `writeback_cycle` | Selects completed instruction results |
| `mux` | Selects between input signals |
| `mux_3_by_1` | Selects between three input signals |

---

# 5. The SIMT GPU

The GPU is responsible for accelerating data-parallel computation.

Our GPU contains sixteen physical execution lanes and four logical warps.

## 5.1 Understanding SIMT

SIMT stands for **Single Instruction, Multiple Thread**.

A single instruction is issued to multiple execution lanes. Each active lane operates on its own data.

Consider the following operation.

\[
C[i]=A[i]+B[i]
\]

Suppose

```text
A = [1, 2, 3, ..., 16]

B = [10, 20, 30, ..., 160]
```

The GPU can distribute these operations across sixteen lanes.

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

    style INS fill:#dbeafe
    style DEC fill:#fef3c7
    style PAR fill:#dcfce7,stroke:#16a34a
```

**Figure 15.** A single GPU instruction operating on independent lane data.

The arithmetic operation is shared, while the operands and results differ between lanes.

The GPU's theoretical arithmetic throughput for a supported operation that can issue every cycle, with all lanes active, is

\[
16\text{ operations per cycle}
\]

At 100 MHz, the corresponding theoretical peak is

\[
16\times100\times10^6
\]

\[
\boxed{1.6\text{ billion lane operations per second}}
\]

This is an ideal arithmetic throughput calculation. Actual application performance depends on instruction scheduling, memory-access patterns, dependencies and lane utilization.

---

## 5.2 Warp organization

A warp is a group of threads that execute together under a shared instruction stream.

Our GPU contains four logical warps, each containing sixteen lane contexts.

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

    style WS fill:#fef3c7,stroke:#d97706
    style W0 fill:#dbeafe
    style W1 fill:#dbeafe
    style W2 fill:#dbeafe
    style W3 fill:#dbeafe
    style EXEC fill:#dcfce7,stroke:#16a34a
```

**Figure 16.** Four logical warps sharing sixteen physical execution lanes.

The total number of logical thread contexts is

\[
N_{\mathrm{threads}}=N_{\mathrm{warps}}\times N_{\mathrm{lanes}}
\]

\[
N_{\mathrm{threads}}=4\times16=64
\]

The GPU maintains sixty-four logical thread contexts while sharing sixteen physical arithmetic lanes.

Each warp maintains execution information including

- Program counter.
- Active-lane mask.
- Register state.
- Memory-stall state.
- Completion state.

### Why do we need multiple warps?

Suppose Warp 0 issues a memory-read instruction.

The requested data may take several cycles to become available.

During this time, another eligible warp may execute instructions.

```mermaid
flowchart LR
    A["Warp 0 Executes"] --> B["Warp 0 Requests Memory"]

    B --> C["Warp 0 Waits"]

    C --> D["Warp 1 Executes"]

    D --> E["Warp 2 Executes"]

    E --> F["Memory Response Arrives"]

    F --> G["Warp 0 Becomes Ready"]

    G --> H["Scheduler Selects Ready Warp"]

    style C fill:#fee2e2
    style D fill:#dcfce7
    style E fill:#dcfce7
    style F fill:#dbeafe
    style H fill:#fef3c7
```

**Figure 17.** Illustrative warp scheduling during a memory stall.

This technique is commonly known as latency hiding.

Its effectiveness depends on whether other warps have independent instructions available and whether the required hardware resources are free.

---

## 5.3 GPU execution workflow

```mermaid
flowchart TD

    A["Select Ready Warp"]
    B["Fetch GPU Instruction"]
    C["Decode Instruction"]
    D["Read Lane Registers"]
    E{"Instruction Type"}

    F["Execute Parallel Arithmetic"]
    G["Generate Memory Requests"]
    H["Update Control Flow"]
    I["Mark Warp Complete"]

    J["Write Back Lane Results"]
    K["Update Warp State"]

    L{"All Warps Complete?"}
    M["Signal GPU Completion"]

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
    style F fill:#dcfce7
    style G fill:#ede9fe
    style M fill:#bbf7d0
```

**Figure 18.** Simplified GPU instruction execution workflow.

The warp scheduler continuously tracks which warps can execute.

The selected warp provides its program counter to instruction memory. The instruction is decoded, operands are retrieved, and the required execution hardware is activated.

Memory instructions are handled through a dedicated memory scheduler.

Once all required warps complete their programs, the GPU signals completion to the system controller.

---

## 5.4 SIMT register file

Each lane computes with 16-bit values. A load takes the low 16 bits of a 32-bit SRAM word. A store places the 16-bit result in the low half and clears the upper half. For example, adding 1 to 65,535 produces zero in a lane. This is why our software reference checks the result modulo 65,536 after each dependent update.

A conventional CPU register file stores a single set of architectural registers.

A SIMT GPU must maintain independent register values for multiple threads.

For example, every thread may execute

```asm
ADD R3, R1, R2
```

However, the contents of `R1`, `R2` and `R3` differ between threads.

```mermaid
flowchart TB
    INSTR["ADD R3, R1, R2"]

    INSTR --> SELECT["Warp and Register Selection"]

    subgraph RF["SIMT Register File"]
        L0["Lane 0 Registers<br/>R1 = 1, R2 = 10"]
        L1["Lane 1 Registers<br/>R1 = 2, R2 = 20"]
        L2["Lane 2 Registers<br/>R1 = 3, R2 = 30"]
        LN["..."]
        L15["Lane 15 Registers<br/>R1 = 16, R2 = 160"]
    end

    SELECT --> L0
    SELECT --> L1
    SELECT --> L2
    SELECT --> LN
    SELECT --> L15

    L0 --> ALU["SIMT ALU"]
    L1 --> ALU
    L2 --> ALU
    LN --> ALU
    L15 --> ALU

    ALU --> WB["Write R3 for Each Active Lane"]

    style RF fill:#dbeafe
    style ALU fill:#dcfce7
    style SELECT fill:#fef3c7
```

**Figure 19.** Independent register values across GPU lanes.

The register file is one of the more resource-intensive components of a programmable parallel processor because it must supply multiple operands and accept results across many lanes.

---

## 5.5 GPU module summary

| Module | Responsibility |
|---|---|
| `gpu_top` | Integrates the complete GPU |
| `warp_scheduler` | Tracks warp states and selects eligible warps |
| `gpu_instruction_memory` | Stores GPU instructions |
| `instruction_decoder` | Extracts instruction fields |
| `gpu_main_decoder` | Generates GPU control signals |
| `imm_gen` | Generates immediate operands |
| `reg_file_simt` | Stores thread and warp register values |
| `simt_alu` | Coordinates parallel arithmetic execution |
| `gpu_lane_isa` | Implements the arithmetic path used by the integrated GPU |
| `gpu_alu` | Provides the general-purpose standalone GPU arithmetic unit |
| `memory_scheduler` | Coalesces and tracks GPU memory transactions |

---

## 5.6 Optimizing the GPU arithmetic unit

One of the most significant implementation challenges arose during FPGA synthesis and timing analysis.

The original general-purpose arithmetic path included hardware for operations such as multiplication and division.

Replicating complex arithmetic hardware across sixteen lanes creates substantial resource and timing costs.

For example, a combinational divider can introduce a long propagation delay. Replicating it across sixteen lanes also increases the area and routing requirements.

The integrated arithmetic path was therefore specialized around the operations required by the implemented GPU instruction set and evaluated workloads.

```mermaid
flowchart TB

    subgraph ORIGINAL["Original General-Purpose Lane"]
        A1["Operands"]

        A1 --> A2["Adder and Subtractor"]
        A1 --> A3["Logical Operations"]
        A1 --> A4["Booth Multiplier"]
        A1 --> A5["Combinational Divider"]

        A2 --> A6["Result Multiplexer"]
        A3 --> A6
        A4 --> A6
        A5 --> A6
    end

    subgraph OPT["Optimized Integrated Lane"]
        B1["Operands"]

        B1 --> B2["Adder and Subtractor"]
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

**Figure 20.** Simplification of the active GPU arithmetic path.

The optimized design allowed multiplication to map efficiently onto dedicated FPGA DSP resources.

The subsequent implementation achieved the 100 MHz timing target. We will examine the corresponding Vivado timing and utilization reports in Part 2.

---

# 6. Unified memory subsystem

The memory subsystem is the central component of this project.

It determines how CPU and GPU requests are accepted, how data is physically organized, and how efficiently the processors can operate concurrently.

## 6.1 Physical memory organization

The shared data memory contains 4,096 words.

Each word contains 32 bits.

Therefore,

\[
Memory=4096\times32
\]

\[
Memory=131,072\text{ bits}
\]

Converting to bytes,

\[
Memory=\frac{131,072}{8}
\]

\[
Memory=16,384\text{ bytes}
\]

\[
\boxed{Memory=16\text{ KiB}}
\]

The memory is divided into sixteen banks.

Each bank contains

\[
\frac{4096}{16}=256\text{ words}
\]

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

    style ARB fill:#fef3c7,stroke:#d97706
    style B0 fill:#dbeafe
    style B1 fill:#dbeafe
    style B2 fill:#dbeafe
    style B3 fill:#dbeafe
    style B15 fill:#dbeafe
    style OUT fill:#ede9fe,stroke:#7c3aed
```

**Figure 21.** Sixteen-bank SRAM organization.

The motivation behind banking is to increase the number of memory words that can be accessed in parallel.

A GPU containing sixteen lanes can potentially require sixteen independent 32-bit words for a single memory instruction.

A single 32-bit memory interface would require multiple transactions to supply all operands.

A sixteen-bank memory can supply one word from each bank when the access pattern permits it.

The resulting line width is

\[
16\times32=512\text{ bits}
\]

\[
\boxed{512\text{ bits}=64\text{ bytes}}
\]

At 100 MHz, the ideal one-line-per-cycle payload bandwidth would be

\[
64\times100\times10^6
\]

\[
\boxed{6.4\text{ GB/s}}
\]

This is a theoretical interface bandwidth. The actual sustained bandwidth depends on arbitration, request acceptance, memory latency and access patterns.

---

## 6.2 CPU and GPU addressing

The CPU uses byte addresses, while the GPU data-memory interface uses word indices.

Since each word occupies four bytes,

\[
WordIndex=\frac{ByteAddress}{4}
\]

For aligned addresses, the hardware can perform this conversion by removing the lowest two address bits.

```verilog
word_address = byte_address >> 2;
```

The bank number is determined by the lowest four bits of the word index.

\[
Bank=WordIndex\bmod16
\]

The remaining bits determine the row.

\[
Row=\left\lfloor\frac{WordIndex}{16}\right\rfloor
\]

The corresponding address decomposition is shown below.

```mermaid
flowchart TB

    A["CPU Byte Address"]

    A --> ROW["Bits 13–6<br/>Row Index"]
    A --> BANK["Bits 5–2<br/>Bank Index"]
    A --> OFFSET["Bits 1–0<br/>Byte Offset"]

    ROW --> SRAM["Selected SRAM Location"]
    BANK --> SRAM

    style A fill:#e2e8f0
    style ROW fill:#dbeafe
    style BANK fill:#dcfce7
    style OFFSET fill:#fef3c7
    style SRAM fill:#ede9fe
```

**Figure 22.** Shared SRAM address decomposition within the 16 KiB region.

### Example address mapping

| CPU byte address | GPU word index | Bank | Row |
|---|---:|---:|---:|
| `0x0000` | 0 | 0 | 0 |
| `0x0004` | 1 | 1 | 0 |
| `0x0008` | 2 | 2 | 0 |
| `0x000C` | 3 | 3 | 0 |
| `0x003C` | 15 | 15 | 0 |
| `0x0040` | 16 | 0 | 1 |
| `0x0044` | 17 | 1 | 1 |
| `0x0080` | 32 | 0 | 2 |
| `0x008C` | 35 | 3 | 2 |
| `0x3FFC` | 4095 | 15 | 255 |

The physical memory arrangement can be visualized as follows.

| Row | Bank 0 | Bank 1 | Bank 2 | Bank 3 | ... | Bank 15 |
|---|---:|---:|---:|---:|---|---:|
| 0 | 0 | 1 | 2 | 3 | ... | 15 |
| 1 | 16 | 17 | 18 | 19 | ... | 31 |
| 2 | 32 | 33 | 34 | 35 | ... | 47 |
| 3 | 48 | 49 | 50 | 51 | ... | 63 |
| ... | ... | ... | ... | ... | ... | ... |
| 255 | 4080 | 4081 | 4082 | 4083 | ... | 4095 |

Each entry represents a word index.

This organization is known as interleaved memory banking.

---

## 6.3 Memory coalescing

The GPU memory scheduler plays a critical role in reducing the number of transactions generated by parallel threads.

Suppose sixteen lanes request consecutive memory words.

```text
Lane 0  → Word 0
Lane 1  → Word 1
Lane 2  → Word 2
Lane 3  → Word 3
...
Lane 15 → Word 15
```

All sixteen requests belong to the same aligned memory line.

The memory scheduler can combine them into a single line request.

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

    style COAL fill:#fef3c7,stroke:#d97706
    style REQ fill:#dcfce7,stroke:#16a34a
    style SRAM fill:#ede9fe,stroke:#7c3aed
    style DIST fill:#dbeafe
```

**Figure 23.** Coalescing sixteen consecutive GPU accesses.

The memory scheduler identifies which lanes requested each word and distributes the returned data to their corresponding destinations.

### Non-contiguous memory access

Now consider the following requests.

```text
Lane 0 → Word 2
Lane 1 → Word 5
Lane 2 → Word 18
Lane 3 → Word 20
```

Words 2 and 5 belong to memory line 0.

Words 18 and 20 belong to memory line 1.

The scheduler must generate separate line transactions.

```mermaid
flowchart LR

    A["Lane Requests<br/>2, 5, 18, 20"]

    A --> C["Memory Coalescer"]

    C --> R1["Line 0<br/>Words 2 and 5"]
    C --> R2["Line 1<br/>Words 18 and 20"]

    R1 --> M["Merge Responses"]
    R2 --> M

    M --> WB["Lane Register Writeback"]

    style C fill:#fef3c7
    style R1 fill:#dbeafe
    style R2 fill:#dcfce7
    style M fill:#ede9fe
```

**Figure 24.** Non-contiguous memory requests spanning two memory lines.

Two programs performing identical arithmetic operations can therefore exhibit significantly different execution times because of their memory-access patterns.

---

# 7. Memory arbitration policies

Once the CPU and GPU share a memory subsystem, we need a mechanism to coordinate simultaneous requests.

We investigated two primary arbitration approaches.

## 7.1 Global arbitration

The initial shared-memory architecture uses global arbitration.

The arbiter treats the memory subsystem as a common resource and grants access to one requester at a time.

```mermaid
flowchart TD

    A["Memory Requests"]
    A --> B{"Memory Available?"}

    B -->|"No"| WAIT["Wait"]
    WAIT --> B

    B -->|"Yes"| C{"Request Source?"}

    C -->|"CPU Only"| CPU["Grant CPU"]
    C -->|"GPU Only"| GPU["Grant GPU"]
    C -->|"Both"| RR["Round-Robin Selection"]

    RR --> CPU
    RR --> GPU

    CPU --> RESP["Memory Response"]
    GPU --> RESP

    RESP --> A

    style WAIT fill:#fee2e2
    style RR fill:#fef3c7
    style CPU fill:#dbeafe
    style GPU fill:#dcfce7
    style RESP fill:#ede9fe
```

**Figure 25.** Simplified global memory arbitration.

Consider the following example.

- The CPU requests bank 3.
- The GPU requests banks 0, 1 and 2.

These requests target physically different banks.

Nevertheless, a global arbitration policy serializes their acceptance.

This can create unnecessary waiting cycles.

---

## 7.2 Precise bank-aware arbitration

To improve the utilization of the banked memory, we developed a more selective arbitration policy.

The controller examines the specific banks required by each processor.

Suppose the GPU requests banks 0, 1 and 2.

The CPU requests bank 3.

The corresponding bank masks are

```text
GPU mask = 0000 0000 0000 0111

CPU mask = 0000 0000 0000 1000
```

A conflict can be detected using a bitwise AND operation.

```verilog
wire conflict;

assign conflict = |(cpu_mask & gpu_mask);
```

For this example,

```text
  0000 0000 0000 0111
& 0000 0000 0000 1000
---------------------
  0000 0000 0000 0000
```

There is no bank conflict.

Provided the other handshake and memory conditions are satisfied, both requests can proceed simultaneously.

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

    style CPU fill:#dbeafe
    style GPU fill:#dcfce7
    style CHECK fill:#fef3c7
    style BOTH fill:#bbf7d0
    style RR fill:#fee2e2
    style B3 fill:#dbeafe
    style B0 fill:#dcfce7
    style B1 fill:#dcfce7
    style B2 fill:#dcfce7
```

**Figure 26.** Simultaneous CPU and GPU access to disjoint memory banks.

### What happens when a conflict exists?

Suppose the CPU now requests bank 2.

```text
GPU mask = 0000 0000 0000 0111

CPU mask = 0000 0000 0000 0100
```

The resulting mask becomes

```text
  0000 0000 0000 0111
& 0000 0000 0000 0100
---------------------
  0000 0000 0000 0100
```

Both processors require bank 2.

The arbiter must resolve the conflict.

### Arbitration comparison

| Property | Global arbitration | Precise arbitration |
|---|---|---|
| Resource considered | Entire memory subsystem | Individual memory banks |
| Simultaneous disjoint access | No | Yes, when eligible |
| Conflict detection | Request-level | Bank-level |
| Hardware complexity | Lower | Higher |
| Potential unnecessary stalls | Higher | Lower |
| Potential concurrency | Lower | Higher |

Precise arbitration does not guarantee a performance improvement for every workload.

When the GPU continuously accesses all sixteen banks, there may be no unused banks available for simultaneous CPU access.

The additional conflict-detection hardware also introduces implementation costs.

This distinction eventually became one of the most important findings of our research.

---

# 8. CPU–GPU communication and synchronization

The CPU requires a mechanism to start GPU execution and determine when the GPU has completed its work.

We implemented this through memory-mapped control registers.

## 8.1 Internal memory map

| Address | Function |
|---|---|
| `0x0000–0x3FFF` | Shared data SRAM |
| `0x4000` | GPU START register |
| `0x4004` | GPU STATUS register |

```mermaid
flowchart TB

    CPU["RISC-V CPU"]

    CPU --> DEC{"Address Decoder"}

    DEC -->|"0x0000–0x3FFF"| SRAM["Shared Data SRAM"]
    DEC -->|"0x4000"| START["GPU START Register"]
    DEC -->|"0x4004"| STATUS["GPU STATUS Register"]

    START --> GPU["SIMT GPU"]
    GPU --> STATUS

    STATUS --> CPU

    style CPU fill:#dbeafe
    style DEC fill:#fef3c7
    style SRAM fill:#ede9fe
    style START fill:#dcfce7
    style STATUS fill:#fee2e2
    style GPU fill:#bbf7d0
```

**Figure 27.** Memory-mapped GPU control interface.

The CPU can control the GPU using ordinary memory-access instructions.

For example, the following simplified RISC-V assembly sequence launches the GPU.

```asm
li x1, 0x4000
li x2, 1
sw x2, 0(x1)
```

The CPU writes the value `1` to the GPU START register.

The address decoder recognizes the control-register address and generates a launch request.

---

## 8.2 GPU status register

The status register contains two important bits.

| Bit | Name | Meaning |
|---:|---|---|
| 0 | BUSY | GPU execution is active |
| 1 | DONE | GPU execution has completed |

The resulting status values are

| Binary value | Decimal value | State |
|---|---:|---|
| `00` | 0 | Idle after reset |
| `01` | 1 | Running |
| `10` | 2 | Completed |

The CPU can poll the status register until the DONE bit becomes high.

```asm
li x1, 0x4004

wait_gpu:
    lw x2, 0(x1)
    andi x2, x2, 2
    beq x2, x0, wait_gpu
```

Once GPU completion is observed, the CPU can proceed with result verification.

---

## 8.3 GPU control state machine

The launch controller can be understood through three conceptual states.

```mermaid
stateDiagram-v2
    [*] --> Idle

    Idle --> Running: START accepted
    Running --> Running: Additional START ignored
    Running --> Completed: All warps halt
    Completed --> Running: New START accepted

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

**Figure 28.** GPU launch and completion state machine.

The DONE signal remains asserted after execution completes until a reset or subsequent accepted launch.

This allows the CPU to detect completion even when it is occupied with another operation at the exact moment the GPU finishes.

---

# 9. Understanding the memory handshake

A critical aspect of integrating independently operating hardware modules is ensuring that requests are neither lost nor executed multiple times.

Our architecture uses a valid-ready handshake.

## 9.1 Valid and ready signals

The requester asserts `valid` when it has a transaction available.

The receiving module asserts `ready` when it can accept the transaction.

A transaction is accepted on a clock edge when both signals are high.

\[
Transfer=Valid\land Ready
\]

| Valid | Ready | Result |
|---:|---:|---|
| 0 | 0 | No transaction |
| 0 | 1 | Receiver available |
| 1 | 0 | Request waiting |
| 1 | 1 | Transaction accepted |

The simplified Verilog implementation is

```verilog
wire transfer;

assign transfer = req_valid && req_ready;
```

When a request is waiting, the requester must maintain its address, data and control information until acceptance.

```mermaid
sequenceDiagram
    participant CPU
    participant ARB as Memory Arbiter
    participant SRAM

    CPU->>ARB: VALID = 1, address and operation
    ARB-->>CPU: READY = 0

    Note over CPU: Hold request stable

    CPU->>ARB: VALID remains 1
    ARB-->>CPU: READY = 0

    Note over CPU: Pipeline remains stalled

    CPU->>ARB: VALID remains 1
    ARB-->>CPU: READY = 1

    ARB->>SRAM: Accept transaction

    SRAM-->>ARB: Registered memory response

    ARB-->>CPU: Response valid and data

    Note over CPU: Pipeline resumes
```

**Figure 29.** Memory transaction under backpressure.

An illustrative cycle-by-cycle transaction is shown below.

| Signal | Cycle 1 | Cycle 2 | Cycle 3 | Cycle 4 |
|---|---:|---:|---:|---:|
| Request valid | 1 | 1 | 1 | 0 |
| Request ready | 0 | 0 | 1 | 1 |
| Request accepted | 0 | 0 | 1 | 0 |
| Response valid | 0 | 0 | 0 | 1 |
| Address | A | A | A | — |

The request remains stable for three cycles and is accepted exactly once.

This mechanism allows the CPU pipeline, GPU memory scheduler and memory controller to operate correctly even when memory access is temporarily unavailable.

---

# 10. Following a complete computation through the system

The easiest way to understand the complete architecture is to follow one computation from initialization to verification.

Our original integration demonstration involved adding two arrays containing sixteen elements.

## 10.1 Memory allocation

Three arrays are allocated in shared SRAM.

| Array | Starting byte address | Ending byte address | Size |
|---|---|---|---:|
| A | `0x0000` | `0x003F` | 64 bytes |
| B | `0x0040` | `0x007F` | 64 bytes |
| C | `0x0080` | `0x00BF` | 64 bytes |

```mermaid
flowchart TB

    subgraph SRAM["Shared SRAM — 16 KiB"]

        A["0x0000–0x003F<br/>Array A<br/>16 words"]

        B["0x0040–0x007F<br/>Array B<br/>16 words"]

        C["0x0080–0x00BF<br/>Array C<br/>16 words"]

        D["0x00C0–0x3FFF<br/>Remaining SRAM"]

    end

    CPU["RISC-V CPU"] -->|"Initialize"| A
    CPU -->|"Initialize"| B
    CPU -->|"Write sentinel"| C

    A --> GPU["SIMT GPU"]
    B --> GPU

    GPU -->|"Store result"| C

    C -->|"Read and verify"| CPU

    style A fill:#dbeafe
    style B fill:#dbeafe
    style C fill:#dcfce7
    style D fill:#e2e8f0
    style CPU fill:#fef3c7
    style GPU fill:#bbf7d0
```

**Figure 30.** Memory layout of the original sixteen-element addition demonstration.

---

## 10.2 Following the fourth element

Let us follow the element at index 3.

Suppose

\[
A[3]=13
\]

\[
B[3]=4
\]

The expected result is

\[
C[3]=13+4
\]

\[
\boxed{C[3]=17}
\]

### Step 1 — CPU initializes the input arrays

The CPU calculates the address of `A[3]`.

\[
Address_{A[3]}=0+3\times4
\]

\[
Address_{A[3]}=12=\text{0x000C}
\]

Similarly,

\[
Address_{B[3]}=64+3\times4
\]

\[
Address_{B[3]}=76=\text{0x004C}
\]

The CPU stores the values at their corresponding memory locations.

| Address | Data |
|---|---:|
| `0x000C` | 13 |
| `0x004C` | 4 |

The CPU also initializes the output location with a sentinel value.

This allows verification logic to detect whether the GPU actually wrote the expected result.

### Step 2 — CPU starts the GPU

The CPU writes `1` to the START register at address `0x4000`.

The launch controller accepts the request and activates GPU execution.

### Step 3 — GPU fetches its instructions

The warp scheduler selects an eligible warp.

The GPU fetches its instruction from its own instruction memory.

The instruction decoder generates the required control signals.

### Step 4 — GPU loads the operands

The GPU uses word-indexed data addresses.

Therefore,

\[
Word_{A[3]}=\frac{12}{4}=3
\]

\[
Word_{B[3]}=\frac{76}{4}=19
\]

The memory scheduler requests the corresponding data.

Both words belong to bank 3, but occupy different rows.

| Operand | Word index | Bank | Row |
|---|---:|---:|---:|
| A[3] | 3 | 3 | 0 |
| B[3] | 19 | 3 | 1 |

The operands are retrieved through the respective memory transactions.

### Step 5 — GPU performs parallel addition

Lane 3 computes

\[
13+4=17
\]

The remaining active lanes perform their corresponding additions concurrently.

### Step 6 — GPU stores the result

The CPU byte address of `C[3]` is

\[
Address_{C[3]}=128+3\times4
\]

\[
Address_{C[3]}=140=\text{0x008C}
\]

The GPU word index is

\[
Word_{C[3]}=\frac{140}{4}=35
\]

The bank and row are

\[
Bank=35\bmod16=3
\]

\[
Row=\left\lfloor\frac{35}{16}\right\rfloor=2
\]

The GPU stores `17` into bank 3, row 2.

### Step 7 — GPU signals completion

After the required warps finish execution, the launch controller updates its status.

```text
BUSY = 0
DONE = 1
```

### Step 8 — CPU verifies the result

The CPU reads address `0x008C`.

The returned value is compared against the expected result.

```text
Expected = 17
Observed = 17

Result = PASS
```

---

## 10.3 Complete transaction sequence

```mermaid
sequenceDiagram
    participant CPU as RISC-V CPU
    participant RAM as Shared SRAM
    participant CTRL as Launch Controller
    participant GPU as SIMT GPU

    CPU->>RAM: Store A[3] = 13 at byte address 12
    CPU->>RAM: Store B[3] = 4 at byte address 76
    CPU->>RAM: Initialize output sentinel

    CPU->>CTRL: Write 1 to START
    CTRL->>GPU: Begin GPU execution
    CTRL-->>CPU: BUSY = 1

    GPU->>RAM: Read word 3
    RAM-->>GPU: Return 13

    GPU->>RAM: Read word 19
    RAM-->>GPU: Return 4

    GPU->>GPU: Lane 3 computes 13 + 4

    GPU->>RAM: Store 17 at word 35

    GPU->>CTRL: All warps complete
    CTRL-->>CPU: DONE = 1

    CPU->>RAM: Read byte address 140
    RAM-->>CPU: Return 17

    CPU->>CPU: Compare observed and expected results
```

**Figure 31.** Complete life cycle of an addition result through the unified architecture.

The CPU and GPU use different addressing conventions while accessing the same physical memory.

No explicit DMA transfer is required between them.

---

# 11. How the Verilog modules work together

In a standalone build, `uma_soc.sv` connects the RISC-V pipeline directly to the memory and launch interfaces. In the refactored KD240 build, `uma_axi.sv` instantiates that same CPU and connects it to the SoC through an exposed request and response interface. The wrapper handles firmware-bank selection, board instrumentation and optical input substitution.

Its primary responsibility is to connect the CPU, GPU, shared-memory subsystem and control logic.

```mermaid
flowchart TB

    TOP["uma_soc.sv"]

    TOP --> CPU["pipeline_top"]
    TOP --> GPU["gpu_top"]
    TOP --> CTRL["Launch and Status Logic"]
    TOP --> MEM["Memory Subsystem"]

    CPU --> FETCH["fetch_cycle"]
    CPU --> DECODE["decode_cycle"]
    CPU --> EXEC["execute_cycle"]
    CPU --> MEMORY["memory_cycle"]
    CPU --> WRITE["writeback_cycle"]
    CPU --> HAZ["hazard_unit"]

    GPU --> WS["warp_scheduler"]
    GPU --> INS["instruction_decoder"]
    GPU --> RF["reg_file_simt"]
    GPU --> ALU["simt_alu"]
    GPU --> MS["memory_scheduler"]

    ALU --> LANE["gpu_lane_isa<br/>16 Lanes"]

    MEM --> ARB["Memory Arbitration"]
    MEM --> SRAM["Banked SRAM"]

    CTRL --> START["START"]
    CTRL --> STATUS["BUSY / DONE"]

    style TOP fill:#fef3c7,stroke:#d97706
    style CPU fill:#dbeafe,stroke:#2563eb
    style GPU fill:#dcfce7,stroke:#16a34a
    style MEM fill:#ede9fe,stroke:#7c3aed
    style CTRL fill:#fee2e2,stroke:#dc2626
```

**Figure 32.** Standalone RTL hierarchy. The board build moves the CPU instance into the AXI wrapper.

```mermaid
flowchart TB
    ARM["ARM host running PYNQ"] -->|"AXI4-Lite"| W["Board wrapper"]
    subgraph PL["Programmable logic, one subsystem"]
        W -->|"Select firmware"| CPU["RISC-V CPU"]
        CPU -->|"Request"| BUS["CPU bus in wrapper"]
        W -->|"Optional optical stimulus"| BUS
        BUS -->|"Address, operation and data"| SOC["SoC with GPU, SRAM and launch control"]
        SOC -->|"Ready and response"| CPU
        SOC -->|"Launch and grant events"| COUNTERS["Measurement counters"]
        COUNTERS -->|"Readback"| W
    end
```

**Figure 32a.** The board wrapper lets us change how we measure a launch without changing the GPU program. Each dual image contains a shared-memory subsystem and a split-memory subsystem.

## 11.1 Understanding hardware concurrency

One of the most important concepts when working with Verilog is that hardware modules operate concurrently.

In a conventional sequential software program, statements execute according to the program's control flow.

In an RTL design, multiple hardware components can operate simultaneously.

```mermaid
flowchart TB

    CLK["Rising Clock Edge"]

    CLK --> CPU["CPU Pipeline Updates"]
    CLK --> GPU["GPU Warp State Updates"]
    CLK --> MEM["Memory Transaction Updates"]
    CLK --> CTRL["Control Register Updates"]

    CPU --> NEXT["Next System State"]
    GPU --> NEXT
    MEM --> NEXT
    CTRL --> NEXT

    NEXT --> CLK

    style CLK fill:#fef3c7
    style CPU fill:#dbeafe
    style GPU fill:#dcfce7
    style MEM fill:#ede9fe
    style CTRL fill:#fee2e2
```

**Figure 33.** Concurrent state updates across the hardware system.

For example, the CPU may be executing an arithmetic instruction while the GPU performs a memory operation and the memory controller returns an earlier response.

All these activities can occur during the same clock cycle.

A simplified sequential logic block might look like this.

```verilog
always_ff @(posedge clk) begin
    if (reset) begin
        busy <= 1'b0;
        done <= 1'b0;
    end
    else if (start_accepted) begin
        busy <= 1'b1;
        done <= 1'b0;
    end
    else if (gpu_completed) begin
        busy <= 1'b0;
        done <= 1'b1;
    end
end
```

The example illustrates how the launch controller can maintain execution state using registers.

At the same time, separate sequential logic blocks update the CPU pipeline registers, GPU warp state and memory responses.

This concurrency is what allows the architecture to execute independent CPU and GPU activities simultaneously.

---

# 12. From a functional prototype to a research platform

Initially, our objective was straightforward.

**Build a custom CPU and GPU, connect them through shared memory, and execute a computation successfully.**

Once we achieved functional integration, another question emerged.

How could we establish whether the unified architecture actually provided a performance advantage?

A successful computation establishes functional correctness for that test case. Establishing performance benefits requires alternative architectures executing equivalent workloads under comparable conditions.

We therefore expanded the project into multiple memory organizations.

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

    style ROOT fill:#fef3c7
    style UMA fill:#dcfce7
    style SPLIT fill:#dbeafe
    style P fill:#bbf7d0
    style OVL fill:#bfdbfe
```

**Figure 34.** Evolution of the evaluated memory architectures.

Each architecture provides a different way to investigate the cost of computation and data movement.

| Architecture | Purpose |
|---|---|
| CPU only | Establish scalar execution behavior |
| Global UMA | Evaluate basic shared-memory operation |
| Precise UMA | Evaluate bank-level concurrency |
| CPU-driven copy | Establish the cost of explicit software copies |
| Serial DMA | Evaluate dedicated hardware transfers |
| Overlapping DMA | Evaluate concurrent communication and computation |

The overlapping DMA architecture became particularly important because it provides a stronger comparison against unified memory.

A DMA engine can transfer the next input while the GPU processes the current input using separate buffers.

Furthermore, if data remains inside accelerator memory across repeated GPU launches, the initial transfer cost can be amortized over multiple computations.

This means that shared memory may initially be faster while separate memory becomes faster as computational reuse increases.

That observation led to our central research question.

> Can we predict when shared memory becomes slower than separate accelerator memory using only a small number of measured execution intervals?

### What the new tests tell us

Consider four jobs with the same amount of CPU work between launches. A short run can reveal a repeating pattern in the time between GPU launches. With a variable checksum loop, the first few launches can miss a later burst of CPU requests. Extrapolating the early pattern then gives the wrong answer.

We tested this difference with a circular shuffle and an update that multiplies two neighboring values. We first measured short runs of each workload and recorded our forecasts. Only then did we run the longer tests. The 864 calibration simulations and 2,016 held-out simulations are separate from the original 7,928.

| Short runs per candidate | Method | Wrong choices under fixed demand | Wrong choices under irregular demand |
|---|---|---:|---:|
| 2 | Straight line through two totals | 2 / 336 | 18 / 672 |
| 2 | Launch intervals | 0 / 336 | 21 / 672 |
| 3 | Least-squares line | 0 / 336 | 11 / 672 |
| 3 | Launch intervals | 0 / 336 | 21 / 672 |

Only 81 fixed and 183 irregular decisions had a single fastest candidate. Choosing either of two tied winners counted as correct. Giving the interval method a third run did not change its rule. These are simulation results on synthetic demand. The hardware measurements below check whether the instrument itself affects execution.

| Mixed workload on the KD240 | Without interval counters | With interval counters |
|---|---:|---:|
| LUTs | 44,520 | 44,643 |
| Flip-flops | 25,578 | 25,724 |
| BRAM tiles | 11 | 11 |
| DSPs | 32 | 32 |
| Worst setup slack at 100 MHz | +1.074 ns | +1.230 ns |
| Worst hold slack | +0.010 ns | +0.011 ns |

Each build ran 120 batches on the KD240. Both produced the same output words and execution-cycle counts. The slack difference reflects two routed implementations. One pair cannot establish that counters improve timing.

### Where the application spends time

For a 512-tap optical equalizer, the ARM processor originally prepared each of 512 small FPGA jobs in Python. Two jobs can reuse the same input samples when their output offset and filter offset add up to the same value. We grouped those jobs and moved the frame loop into a single native ARM call. The programmable logic kept the samples between jobs while the driver changed the coefficients.

On the same optical overlay, median shared-memory frame time fell from 297.64 ms to 152.00 ms. Grouped overlapping DMA took 155.87 ms. Fixed-point NumPy on the ARM completed the same calculation in 5.44 ms. We tested one synthetic optical frame and 23 random input vectors with the same filter. The FPGA paths still read 262,144 result words per frame. That is a useful target for the next design change.

---

# 13. Conclusion

In the first stage of this project, we designed and integrated a complete heterogeneous computing architecture using Verilog and SystemVerilog.

The architecture combines a five-stage pipelined RISC-V CPU, a four-warp sixteen-lane SIMT GPU, and a sixteen-bank shared SRAM subsystem.

The CPU initializes data, launches GPU programs, performs independent work and verifies results. The GPU executes data-parallel instructions across multiple lanes. A dedicated memory scheduler combines GPU requests, while the shared-memory controller coordinates access between processors.

The project established several important architectural principles.

- Shared physical memory eliminates explicit CPU–GPU data copies.
- Memory banking enables parallel access to multiple data words.
- Memory coalescing reduces the number of GPU transactions.
- Warp scheduling can hide some memory-access latency.
- Valid-ready handshakes ensure correct operation during memory stalls.
- Bank-aware arbitration can enable simultaneous CPU and GPU access.
- Computational reuse can change which memory architecture performs best.

The most important lesson was that eliminating data transfers does not automatically guarantee superior performance.

An architecture must also account for memory contention, synchronization, available bandwidth, concurrent processor activity and the number of times data is reused.

These considerations transformed our initial integration project into an experimental platform for studying heterogeneous memory architectures.

---

## Coming in Part 2 — From Verilog to Silicon

In Part 2, we will follow the complete hardware development process, including

- RTL implementation methodology.
- CPU and GPU firmware generation.
- Icarus Verilog and Verilator simulation.
- Functional and UVM verification.
- Memory architecture comparisons.
- Vivado synthesis and implementation.
- FPGA timing failures and their resolution.
- Resource utilization and timing graphs.
- Post-route timing simulation.
- Implementation of the eleven research configurations and the matched counter comparison at 100 MHz.
- Bitstream and PYNQ overlay generation.

Part 3 will cover physical KD240 experiments, the mathematical performance model, architectural crossover prediction, optical communication experiments, ARM-only comparisons and the limits of the prediction model.
