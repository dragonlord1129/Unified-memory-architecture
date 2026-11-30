// ============================
// Instruction Memory Module
// ============================
module cpu_instruction_memory #(parameter MEMFILE = "programs/cpu_add.hex") (
    input rst,                   // Reset signal
    input [31:0] A,              // Address to fetch instruction
    output [31:0] RD             // Instruction read
);
    reg [31:0] memory [0:1023]; // Instruction memory array

    assign RD = (!rst || A[31:12] != 0) ? 32'h00000000 : memory[A[11:2]];

    initial begin
        $readmemh(MEMFILE, memory); // Load instructions from file
    end
endmodule
