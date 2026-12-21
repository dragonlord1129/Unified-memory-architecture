// ============================
// Instruction Memory Module
// ============================
module cpu_instruction_memory #(parameter MEMFILE = "programs/cpu_add.hex") (
`ifdef FIR_DUAL
    input reuse27,
`endif
    input rst,                   // Reset signal
    input [31:0] A,              // Address to fetch instruction
    output [31:0] RD             // Instruction read
);
`ifdef FIR_DUAL
    // Two complete 4 KiB firmware banks. The selector is stable throughout a batch.
    reg [31:0] memory [0:2047];
    assign RD = (!rst || A[31:12] != 0) ? 32'b0 : memory[{reuse27,A[11:2]}];
`else
    reg [31:0] memory [0:1023]; // Instruction memory array

    assign RD = (!rst || A[31:12] != 0) ? 32'h00000000 : memory[A[11:2]];

`endif
    initial begin
        $readmemh(MEMFILE, memory); // Load instructions from file
    end
endmodule
