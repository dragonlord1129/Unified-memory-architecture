// Combinational lane for the operations reachable through gpu_main_decoder.
// MUL returns the low word, identical for signed and unsigned operands.
module gpu_lane_isa #(parameter WIDTH = 16) (
    input [WIDTH-1:0] A, B,
    input [3:0] ALUControl,
    output reg [WIDTH-1:0] result
);
    (* use_dsp = "yes" *) wire [WIDTH-1:0] product;
    assign product = A * B;
    always @* begin
        case (ALUControl)
            4'h0: result = A + B;
            4'h1: result = A - B;
            4'h2: result = A & B;
            4'h3: result = A | B;
            4'h4: result = A ^ B;
            4'h5: result = product;
            default: result = 0;
        endcase
    end
endmodule
