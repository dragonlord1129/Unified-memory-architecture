// 4096 words interleaved across sixteen single-port banks.
module shared_sram (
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
    wire available = !reset && !cpu_rsp && !gpu_rsp;
    assign cpu_ready = available && (!gpu_valid || !prefer_gpu);
    assign gpu_ready = available && (!cpu_valid || prefer_gpu);
    wire cpu_fire = cpu_ready && cpu_valid;
    wire gpu_fire = gpu_ready && gpu_valid;
    wire cpu_legal = cpu_addr[31:14] == 0 && cpu_addr[1:0] == 0;
    wire gpu_legal = gpu_addr[15:12] == 0 && gpu_addr[3:0] == 0;
    wire [7:0] row = gpu_fire ? gpu_addr[11:4] : cpu_addr[13:6];
    reg [3:0] cpu_bank;
    assign cpu_rdata = gpu_rdata[cpu_bank];

    always @(posedge clk) begin
        cpu_rsp <= cpu_fire;
        gpu_rsp <= gpu_fire;
        if (reset) begin
            prefer_gpu <= 0;
            fault <= 0;
        end else begin
            if (cpu_fire || gpu_fire) prefer_gpu <= cpu_fire;
            if (cpu_fire) cpu_bank <= cpu_addr[5:2];
            if ((cpu_fire && !cpu_legal) || (gpu_fire && !gpu_legal)) fault <= 1;
        end
    end

    for (genvar i=0; i<16; i=i+1) begin : banks
        reg [31:0] words [0:255];
        reg [31:0] read_data;
        wire scalar = cpu_fire && cpu_addr[5:2] == i;
        always @(posedge clk) begin
            if (gpu_fire || scalar) begin
                if ((gpu_fire && gpu_legal) || (scalar && cpu_legal)) begin
                    if (gpu_fire ? (gpu_write && gpu_mask[i]) : cpu_write)
                        words[row] <= gpu_fire ? gpu_wdata[i] : cpu_wdata;
                    else
                        read_data <= words[row];
                end else read_data <= 0;
            end
        end
        assign gpu_rdata[i] = read_data;
    end
endmodule
