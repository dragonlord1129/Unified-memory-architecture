// ============================
// PC Module
// ============================
module PC (
    input enable, clk, rst,             // Clock and reset signals
    input [31:0] PC_next,       // Next program counter value
    output reg [31:0] PC        // Current program counter
);
    always @(posedge clk) begin
        if (!rst)
            PC <= 0;
        else if (enable)
            PC <= PC_next;      // Update PC on clock edge

    end
endmodule
