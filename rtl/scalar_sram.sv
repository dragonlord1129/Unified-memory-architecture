// One synchronous word port with the same one-response-per-request contract as shared_sram.
module scalar_sram #(parameter WORDS = 4096, parameter PORT_GAP=0)(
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
    localparam CW = $clog2(PORT_GAP+2);
    reg [CW-1:0] cooldown;
    always @(posedge clk) begin
        if (reset) cooldown <= 0;
        else if (valid && ready) cooldown <= CW'(PORT_GAP+1);
        else if (cooldown!=0) cooldown <= cooldown-1'b1;
    end
    assign ready = !reset && !rsp && (PORT_GAP==0 || cooldown==0);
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
