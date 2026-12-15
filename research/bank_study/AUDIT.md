# Starting point and implementation sequence

The working directory itself is the Git checkout. Original inputs and tool versions are recorded in original/. README.md, research/activity/ and report/progress/ already contained local work. The legacy targets in Makefile build three CPU-driven demonstrations and three directed tests. UVM adds transaction-level checks and a deliberate wrong-image run. research/bench.py compiles a different Verilator binary per mode, generates paired CPU/GPU ROMs and compares each CPU readback with firmware.oracle.

The CPU holds its memory-stage instruction, marks each accepted request issued, captures returned loads, and forwards the registered result. An accepted write of 1 to 0x4000 starts a reset-initialized GPU while idle. STATUS at 0x4004 bypasses SRAM. The warp scheduler chooses among four contexts with sixteen lanes. The coalescer groups unserviced active lanes by aligned GPU word address and scatters returned words by low offset. PACK produces a store mask only. CPU address bits 5:2 identify a bank, bits above 5 select the row. All sixteen banks have one synchronous port. One response blocks new grants for both clients. The split device aperture maps 0x2000–0x3fff onto an 8 KB banked device store and leaves a separate 8 KB scalar host memory. Unified memory has 4096 words. Instruction memories are independent.

Marker writes to byte address 0x1ff0 delimit execution after initialization and before host readback. Legacy polling reads word zero, overwrites the same register with STATUS, then branches. Thus CPU polling adds both instruction latency and traffic to shared banks. The historical results measure both effects. Physical scripts route one ROM/part/constraint, sweep that fixed placement, and estimate power from simulation activity. An XC7 functional netlist pass and delay-annotated timeout are historical evidence only.

Sequence: reproduce historical tests and CSV; separate host policy from architecture; implement bounded DMA through actual memory ports; implement disjoint grants and precise demand; compare matched kernels and stress conflicts before interpreting throughput. Record remaining physical, scale and model experiments separately.

## Implementation record

| Stage | Artifact and result |
|---|---|
| Historical reproduction | Original 84-row cycle file reproduced byte for byte. Default polling and architecture preserved |
| Host-policy correction | Status-only and same-instruction-count control removed matrix SRAM polling. Global GPU lost grants fell from 508 to zero |
| Memory RTL | Word DMA, conservative load reservations, separate coalescer load offsets and disjoint grants implemented and verified |
| Experiments | 1,083 SoC cases, 360 version-checked residency cases and 216 fixed-arrival controller traces. CPU checksum and GPU finish independently timestamped |
| Verification | Thirty bank scoreboards, integrated DMA ownership and held requests, six UVM positives, a negative control, arithmetic boundaries and a 12-step DMA SAT proof |
| Physical results | Six routed K24 variants and matched RTL-SAIF reports. Detailed post-route simulation outcomes are in the research report |
| Analysis | Transfer and reuse residuals, measured counter tables, vector charts, related work and acceptance review are linked from README.md |
