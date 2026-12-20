// One synchronous word port with the same one-response-per-request contract as shared_sram.
module scalar_sram #(parameter WORDS = 4096)(
    input clk, reset, valid, write,
    input [31:0] addr, wdata,
    output ready, output reg rsp, output reg [31:0] rdata, output reg fault
);
    `ifdef SPLIT_SRAM_BRAM
    (* ram_style = "block" *)
    `endif
    reg [31:0] words [0:WORDS-1];
    wire legal = addr < WORDS * 4 && addr[1:0] == 0;
    wire [$clog2(WORDS)-1:0] index = addr[2 +: $clog2(WORDS)];
    assign ready = !reset && !rsp;
    always @(posedge clk) begin
        rsp <= valid && ready;
        if (reset) fault <= 0;
        if (valid && ready) begin
            if (!legal) begin
                fault <= 1;
                rdata <= 0;
            end else if (write) words[index] <= wdata;
            else rdata <= words[index];
        end
    end
endmodule
