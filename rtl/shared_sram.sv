// 4096 words interleaved across sixteen single-port banks.
module shared_sram #(parameter WORDS = 4096, parameter BANK_MODE=0, parameter PORT_GAP=0) (
    input clk, reset,
    input cpu_valid, cpu_write,
    input [31:0] cpu_addr, cpu_wdata,
    output cpu_ready,
    output reg cpu_rsp,
    output [31:0] cpu_rdata,
    input gpu_valid, gpu_write,
    input [15:0] gpu_addr, gpu_mask,
    input [31:0] gpu_wdata [0:15],
    output gpu_ready,
    output reg gpu_rsp,
    output wire [31:0] gpu_rdata [0:15],
    output reg fault
);
    reg prefer_gpu;
    // Minimum grant interval is two cycles plus PORT_GAP. Responses
    // retain their original one-cycle latency.
    localparam CW = $clog2(PORT_GAP+2);
    reg [CW-1:0] cooldown;
    wire available = !reset && !cpu_rsp && !gpu_rsp && (PORT_GAP==0 || cooldown==0);
    // In precise mode gpu_mask carries demanded word offsets for reads as well.
    wire [15:0] demand = (gpu_write || BANK_MODE==2) ? gpu_mask : 16'hffff;
    wire disjoint = BANK_MODE!=0 && !demand[cpu_addr[5:2]] &&
        cpu_addr<WORDS*4 && cpu_addr[1:0]==0 && gpu_addr<WORDS && gpu_addr[3:0]==0;
    assign cpu_ready = available && (!gpu_valid || !prefer_gpu || disjoint);
    assign gpu_ready = available && (!cpu_valid || prefer_gpu || disjoint);
    wire cpu_fire = cpu_ready && cpu_valid;
    wire gpu_fire = gpu_ready && gpu_valid;
    always @(posedge clk) begin
        if (reset) cooldown <= 0;
        else if (cpu_fire || gpu_fire) cooldown <= CW'(PORT_GAP+1);
        else if (cooldown!=0) cooldown <= cooldown-1'b1;
    end
    wire cpu_legal = cpu_addr < WORDS * 4 && cpu_addr[1:0] == 0;
    wire gpu_legal = gpu_addr < WORDS && gpu_addr[3:0] == 0;
    localparam ROW_BITS = $clog2(WORDS / 16);

    reg [3:0] cpu_bank;
    assign cpu_rdata = gpu_rdata[cpu_bank];

    always @(posedge clk) begin
        cpu_rsp <= cpu_fire;
        gpu_rsp <= gpu_fire;
        if (reset) begin
            prefer_gpu <= 0;
            fault <= 0;
        end else begin
            if (cpu_fire ^ gpu_fire) prefer_gpu <= cpu_fire;
            if (cpu_fire) cpu_bank <= cpu_addr[5:2];
            if ((cpu_fire && !cpu_legal) || (gpu_fire && !gpu_legal)) fault <= 1;
        end
    end

    for (genvar i=0; i<16; i=i+1) begin : banks
        `ifdef SPLIT_SRAM_BRAM
        (* ram_style = "block" *)
        `endif
        reg [31:0] words [0:WORDS/16-1];
        // Keep the invalid-address zero mux off the LUTRAM output FF's R pin.
`ifdef K24_DMA_REQUEST_DATA
`ifndef SPLIT_SRAM_BRAM
        (* EXTRACT_RESET = "no" *)
`endif
`endif
        reg [31:0] read_data;
        wire scalar = cpu_fire && cpu_addr[5:2] == i;
        wire line_bank = gpu_fire && (BANK_MODE==0 || demand[i] || !gpu_legal);
        wire [ROW_BITS-1:0] row = line_bank ? gpu_addr[4 +: ROW_BITS] : cpu_addr[6 +: ROW_BITS];
        always @(posedge clk) begin
            if (line_bank || scalar) begin
                if ((line_bank && gpu_legal) || (scalar && cpu_legal)) begin
                    if (line_bank ? (gpu_write && gpu_mask[i]) : cpu_write)
                        words[row] <= line_bank ? gpu_wdata[i] : cpu_wdata;
                    else
                        read_data <= words[row];
                end else read_data <= 0;
            end
        end
        assign gpu_rdata[i] = read_data;
    end
endmodule
