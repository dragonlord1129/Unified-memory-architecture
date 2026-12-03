# A visual guide to the CPU–GPU shared-memory system

Follow one addition from the first CPU store to the last CPU readback. The running example uses the shipped addition firmware and its first launch. **Yellow** indicates an input to the pictured operation, **red** an output, and **blue** intermediate data or state. Gray boxes perform the operation. Green text gives signal widths where shown. Arrows in datapaths carry values; arrows in state and sequence diagrams show transitions. The diagrams omit incidental wiring so each answers one question.

| Start with a question | Follow the diagrams |
|---|---|
| What does this chip actually do? | [System and program](#system-and-program) |
| How does the CPU start work and wait for memory? | [CPU and launch](#cpu-and-launch) |
| How can one instruction produce sixteen results? | [Warps and lanes](#warps-and-lanes) |
| How do lane addresses turn into SRAM transactions? | [Memory transactions](#memory-transactions) |
| How do we know the answer is correct and faster? | [Verification and performance](#verification-and-performance) |

For the complete port diagrams, drill down into the [CPU modules](../../README.md#cpu-modules), [GPU modules](../../README.md#gpu-modules) or [system modules](../../README.md#system-modules).

## System and program

### 1. What can an observer see at the top?

![Top-level black box with clock and reset on the left and busy, done and fault on the right](boundary.svg)

The top-level module boots from instruction images. Its external pins carry clock, reset and status. The CPU inside the box initializes the input arrays. To observe an individual answer, follow an internal CPU load response in simulation. A high done pin tells you that the GPU finished the launch; the firmware still has to check the data. [Top module](../../rtl/uma_soc.sv)

### 2. What is shared?

![Separate CPU and GPU instruction paths leading to one shared data SRAM](map.svg)

Follow the upper and lower instruction paths separately. The CPU fetches RV32I-subset instructions. The GPU fetches its own instruction encoding. Their data requests converge at the SRAM arbiter. A CPU access to a control address instead takes the MMIO path. Read responses return to the requester; the arrows here emphasize the outbound paths. [CPU](../../rtl/cpu/pipeline_top.v) · [GPU](../../rtl/gpu/gpu_top.sv) · [Banks](../../rtl/shared_sram.sv)

### 3. Who owns each step of an addition?

![CPU prepares the buffers, GPU computes and CPU checks the output](job.svg)

The CPU writes 16 words each to A, B and C. It fills C with −2 so an unwritten destination is easier to detect. The GPU loads A and B, adds lane by lane, then stores into C. The CPU can read those same locations immediately after observing completion. In the first launch, lane 3 gets A[3] = 13 and B[3] = 4; the checker expects **C[3] = 17**. [Firmware generator](../../programs/build_demo.py) · [Addition GPU image](../../programs/gpu_add.hex)

### 4. Is a CPU store writing data or issuing a command?

![Address decoder separating shared SRAM from START and STATUS](address.svg)

In UMA mode, A begins at CPU byte address 0x0000, B at 0x0040 and C at 0x0080. Writing 1 to 0x4000 starts an idle GPU. Reading 0x4004 returns busy in bit 0 and done in bit 1. A store of 1 to C[0] would only change array data. The address determines the destination. [Address decode](../../rtl/uma_soc.sv)

## CPU and launch

### 5. How does a CPU store reach SRAM?

![Five CPU stages from instruction fetch to register writeback](cpu.svg)

Fetch supplies the instruction. Decode reads its register operands and forms the immediate. Execute adds the base and offset for a load or store. The memory interface presents the address and, for a store, the write data. A load eventually supplies register writeback; a store completes on its memory response. A taken branch redirects fetch and suppresses younger wrong-path work. [Pipeline wiring](../../rtl/cpu/pipeline_top.v) · [Execute](../../rtl/cpu/execute_cycle.v)

### 6. How can the next instruction use a result before writeback?

![Three candidate operand sources feeding the execute forwarding mux](forward.svg)

Consider an instruction computing an address immediately followed by a store using it. The hazard unit compares the source register number against pending destinations. A matching memory-stage producer takes priority over a matching writeback producer because it is younger. Register zero is excluded. Without a match, execute uses the operand carried from decode. [Hazard unit](../../rtl/cpu/hazard_unit.v)

### 7. Why does a stalled CPU load issue only once?

![A load proceeds from a held request to one acceptance, one response and one captured word](load.svg)

An acceptance occurs at a rising clock edge with both valid and ready high. The CPU sets `issued` while waiting, which suppresses another acceptance for the same instruction. When `rsp_valid` arrives, it captures the 32-bit word. The registered `load_returned` flag then permits the pipeline to advance. This register also breaks the combinational timing path from SRAM through forwarding into execute. [Load control](../../rtl/cpu/pipeline_top.v) · [Stall test](../../tests/cpu_stall_tb.sv)

### 8. How does a second launch start cleanly?

![Controller states showing busy and done across launch, finish and relaunch](launch.svg)

The GPU reset input is asserted while the SoC is in reset or busy is low. An accepted START raises busy and clears done. Completion drops busy and sets done, so the CPU can observe completion by polling later. The next accepted START drops done again. The diagram omits reset transitions for readability; top-level reset clears both status bits. [Launch controller](../../rtl/uma_soc.sv)

## Warps and lanes

### 9. What is the difference between a warp and a lane?

![Four warp contexts feeding RUN and SWITCH scheduling states](warp.svg)

A **warp** owns an instruction position and execution state. A **lane** computes one element of that warp’s instruction. Four warp contexts start at instruction indices 0, 64, 128 and 192. RUN processes one eligible warp. A memory issue stalls that warp and SWITCH searches for another runnable one. Memory completion clears the originating warp’s stall. HALT marks one warp finished. GPU done is the AND of all four finished bits, independent of which warp is selected. [Warp scheduler](../../rtl/gpu/warp_scheduler.sv)

### 10. How is an instruction shared but its data different?

![One warp instruction feeding a register file and sixteen ALU lanes](gpu.svg)

One 32-bit instruction supplies an opcode, destination, two source register numbers and an immediate field. The control decoder chooses the operation. All enabled lanes see the same register numbers, but each reads its own values. Arithmetic writes per-lane results. Memory instructions send per-lane addresses and associated metadata to the memory scheduler. [Field decoder](../../rtl/gpu/instruction_decoder.v) · [Control](../../rtl/gpu/main_decoder.v) · [SIMT ALU](../../rtl/gpu/simt_alu.sv)

### 11. Where does a lane get its identity?

![Register reads indexed by warp, register and lane, including r0 and r15](registers.svg)

In any warp, reading GPU r15 in lane 3 yields 3; in lane 9 it yields 9. Thus the same address calculation can select a different element in every lane. Reading r0 yields zero. Registers r1 through r14 hold per-warp, per-lane data. Normal ALU writeback and returning load writeback have separate ports, and masks control which lanes update. [SIMT register file](../../rtl/gpu/reg_file_simt.sv)

### 12. Why does the first addition produce zero?

![First demo lane showing a 32-bit SRAM word narrowed to 16 bits and widened on store](width.svg)

The CPU stores −1 as 0xFFFFFFFF in A[0]. The GPU load selects its low 16 bits. Adding B[0] = 1 wraps to zero in 16-bit arithmetic. The store path zero-extends this result back to a 32-bit SRAM word. This example explains why the CPU oracle masks addition results to 16 bits and why the SRAM word width alone does not determine arithmetic precision. [GPU width adapters](../../rtl/gpu/gpu_top.sv) · [Expected values](../../programs/build_demo.py)

## Memory transactions

### 13. How do sixteen independent addresses become line requests?

![Coalescing loop selecting a leader and grouping lanes in its line](coalesce.svg)

The memory scheduler picks one active, unserved lane. Its word address selects a 16-word line. Other active lanes targeting that line become members of the transaction. Loads distribute returned words by lane offset; stores steer lane data to word positions and set the corresponding mask bits. The scheduler repeats until it has served all active lanes. [Coalescer](../../rtl/gpu/memory_scheduler.sv)

### 14. Can four lanes need two transactions?

![Worked coalescing example mapping four addresses onto two lines and masks](line.svg)

In this illustrative store, lanes target word addresses 32, 34, 47 and 48. Addresses 32–47 share a line, so offsets 0, 2 and 15 set bits in **0x8005**. Word 48 begins the next line, whose mask is **0x0001**. A mask bit identifies a *word position in the outgoing line*. That is why lane 2 can activate bit 15. [Line membership and store packing](../../rtl/gpu/memory_scheduler.sv)

### 15. Where exactly is the example result C[3]?

![Mapping the CPU byte address 0x008C to bank 3 and row 2](banks.svg)

C starts at byte 128. Its fourth word is at 128 + 3 × 4 = 140, or **0x008C**. The GPU calls this word **35**. In a 16-bank array, word 35 selects bank 3 and row 2. A GPU line store at word base 32 with mask bit 3 set and a later CPU load at byte address 0x008C therefore reach the same physical word. Each bank has 256 rows in the 16 KiB build. [Bank implementation](../../rtl/shared_sram.sv)

### 16. What if CPU and GPU want SRAM together?

![Arbiter granting a scalar word or a GPU line and sending a response](arbiter.svg)

The arbiter accepts one client when there is no pending CPU or GPU response. If both request, a preference bit chooses the winner. An accepted CPU request gives the GPU preference next time; an accepted GPU request favors the CPU. The losing client waits. A legal masked GPU store can update multiple banks in the same row on one grant. Invalid accepted addresses set the fault flag until reset. [Arbitration and fault logic](../../rtl/shared_sram.sv)

### 17. Which memory-scheduler states should appear in a waveform?

![Memory scheduler state machine showing separate load and store routes through PACK](memoryfsm.svg)

REQ_CHECK snapshots the queue entry. REQ computes line membership and detects whether work remains. A store passes through PACK to register its word enables and payload; a load goes directly to WAIT. WAIT requires acceptance, and CAPTURE requires a response. Follow the loop through REQ until DONE returns the warp ID to the scheduler. Separating selection, packing and acceptance reduces the combinational work in one clock period. [Scheduler RTL](../../rtl/gpu/memory_scheduler.sv)

## Verification and performance

### 18. What changes in the two baselines?

![Scalar, unified and split-memory paths starting from the same CPU initialization](modes.svg)

Scalar firmware performs the arithmetic itself. UMA firmware launches the GPU on the CPU-initialized buffers. Split firmware copies inputs through a CPU-visible window into private GPU SRAM and copies the results back. Every configuration has 16 KiB of logical data capacity. Only the two accelerator configurations execute the GPU kernel. [Scalar SRAM](../../rtl/scalar_sram.sv) · [Split SRAM](../../rtl/split_sram.sv) · [Benchmark firmware](../../research/firmware.py)

### 19. What proves that the GPU computed the right answer?

![Independent expected results and observed CPU readbacks entering a checker](checks.svg)

The research testbench checks the CPU readback address and compares each word with a software oracle. That verifies host visibility as well as arithmetic. The shipped demo additionally compares results in CPU firmware, repeats with new inputs and writes its pass flag at byte 0x0100. For the running example, checking only done would miss a store to bank 2 instead of bank 3; checking C[3] for 17 detects it. [Benchmark checker](../../research/benchmark_tb.sv) · [Demo firmware](../../programs/build_demo.py)

### 20. Which cycles count toward speedup?

![Benchmark timing interval between accepted start and stop marker stores](measure.svg)

The measured interval runs between the two accepted benchmark marker stores. The first marker is distinct from the GPU START register. For the strided workload, split memory takes 31,782 cycles and UMA takes 1,157. GPU-busy time actually rises from 1,031 to 1,137 cycles. Removing the CPU copies more than pays for that extra time. CPU initialization and post-run verification are outside both intervals. [Counters](../../research/results/cycles.csv) · [Manuscript figures](../../research/publication/README.md)

### 21. What does an actual store look like?

![Captured waveform from the shipped addition demo](../waveforms/add-store.png)

Use the captured addition trace alongside diagrams 13–17. Locate the GPU store request, then identify the edge where it is accepted. Use the aligned line address and mask to identify the destination words. Finally follow a later CPU readback to verify the stored value. A request visible for several cycles represents one transfer for each accepting edge. This capture documents the demo; the timing table above uses the separate research benchmark. [Original VCD](../waveforms/add.vcd) · [Waveform walkthrough](../../README.md#read-the-original-simulated-waveforms)

## Check your understanding

| Question | Answer |
|---|---|
| Why can two processors use different numeric addresses for C[3]? | The CPU uses byte address 140, while the GPU uses word index 35. Both select row 2, bank 3. |
| If lane 2 stores to word 47, which enable bit is set? | Bit 15 of the line beginning at word 32. |
| Can one halted warp end a launch? | All four finished bits must be set. |
| Why can GPU-busy time increase while the job finishes sooner? | Shared SRAM introduces contention but removes host-side copies outside the busy interval. |
| How would you debug a correct done pulse with a wrong C[3]? | Check the lane result, outgoing store mask bit 3, accepted line base 32, and CPU read response at 0x008C, in that order. |

[Full RTL module-by-module reference](../../README.md#rtl-module-reference) · [Regenerate the SVGs using Graphviz](render.py)
