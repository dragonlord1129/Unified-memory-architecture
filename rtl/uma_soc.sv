module uma_soc #(
    parameter CPU_IMAGE = "programs/cpu_add.hex",
    parameter GPU_IMAGE = "programs/gpu_add.hex",
    parameter SPLIT = 0,
    parameter CPU_ONLY = 0, parameter DMA=0, parameter BANK_MODE=0, parameter BASED_LAUNCH=0
)(
    input clk, reset,
`ifdef FIR_INPUT
    input [15:0] preload,
    output wire consume,
`endif
`ifdef FIR_DUAL
    input reuse27,
`endif

    output reg busy, done,
    output fault
`ifdef UMA_AXI_MONITOR
    , output wire marker_valid, read_response, dma_active, dma_error, dma_word
    , output wire [31:0] marker_value, read_value
`endif
);
    wire cpu_valid, cpu_write, cpu_ready, cpu_rsp;
    wire [31:0] cpu_addr, cpu_wdata, cpu_rdata;
    pipeline_top #(.MEMFILE(CPU_IMAGE)) cpu (
`ifdef FIR_DUAL
        .reuse27(reuse27),
`endif

        .clk(clk), .rst(!reset), .req_valid(cpu_valid), .req_write(cpu_write),
        .req_addr(cpu_addr), .req_wdata(cpu_wdata), .req_ready(cpu_ready),
        .rsp_valid(cpu_rsp), .rsp_data(cpu_rdata)
    );

    if ((CPU_ONLY && SPLIT) || (DMA && !SPLIT) || (BANK_MODE!=0 && (CPU_ONLY || SPLIT)) || BANK_MODE<0 || BANK_MODE>2)
        initial $fatal(1,"Unsupported memory configuration");
    wire dma_control = DMA && cpu_addr[31:4]==28'h401 && cpu_addr[1:0]==0;
    wire [31:0] dma_status;
    wire control = dma_control || cpu_addr == 32'h4000 || cpu_addr == 32'h4004;
    wire ram_ready, ram_rsp;
    wire [31:0] ram_rdata;
    reg control_rsp;
    // Keep MMIO address decode on D. A decoded synchronous reset can glitch after routing.
    (* EXTRACT_RESET = "no" *) reg [31:0] control_data;
    // Optional START encoding: line-aligned word offset in bits 11:4.
    // Latch only at an accepted launch. Reject offsets outside device SRAM.
    wire start_cmd = BASED_LAUNCH ?
        (cpu_wdata[3:0]==1 && cpu_wdata[31:12]==0 && (!SPLIT || !cpu_wdata[11])) :
        cpu_wdata==1;
    reg [7:0] base_line;
    wire gpu_finished;
    assign cpu_ready = control ? !reset && !control_rsp : ram_ready;
    assign cpu_rsp = control_rsp || ram_rsp;
    assign cpu_rdata = control_rsp ? control_data : ram_rdata;
    always @(posedge clk) begin
        control_rsp <= cpu_valid && control && cpu_ready;
        if (reset) begin
            base_line <= 0;
            busy <= 0;
            done <= 0;
        end else begin
            if (busy && gpu_finished) begin
                busy <= 0;
                done <= 1;
            end
            if (cpu_valid && control && cpu_ready) begin
                control_data <= dma_control ? dma_status : cpu_addr == 32'h4004 ? {30'b0,done,busy} : 0;
                if (cpu_write && cpu_addr == 32'h4000 && start_cmd && !busy) begin
                    base_line <= cpu_wdata[11:4];
                    busy <= 1;
                    done <= 0;
                end
            end
        end
    end

`ifdef UMA_AXI_MONITOR
    // Passive taps only. Keep the original port list for standalone builds.
    assign marker_valid = cpu_valid && cpu_ready && cpu_write && cpu_addr == 32'h1ff0;
    assign marker_value = cpu_wdata;
    reg pending_load;
    always @(posedge clk) begin
        if (reset) pending_load <= 0;
        else if (cpu_valid && cpu_ready) pending_load <= !cpu_write && !control;
        else if (ram_rsp) pending_load <= 0;
    end
    assign read_response = pending_load && ram_rsp;
    assign read_value = ram_rdata;
    assign dma_active = DMA ? dma_status[0] : 1'b0;
    assign dma_error = DMA ? dma_status[2] : 1'b0;
    if (!SPLIT) assign dma_word = 1'b0;
`endif

    wire line_valid, line_write, line_ready, line_rsp;
    wire [15:0] line_addr, line_mask, line_read_mask;
    wire [16:0] physical = {1'b0,line_addr} + {5'b0,base_line,4'b0};
    wire [15:0] memory_line = BASED_LAUNCH ?
        (physical[16] ? 16'hffff : physical[15:0]) : line_addr;
    wire [31:0] line_wdata [0:15], line_rdata [0:15];
    if (!CPU_ONLY) begin : simt
        gpu_top #(.MEMFILE(GPU_IMAGE)) gpu (
            .clk(clk), .rst(reset || !busy), .done(gpu_finished),
            .line_valid(line_valid), .line_write(line_write), .line_ready(line_ready),
            .line_rsp_valid(line_rsp), .line_addr(line_addr), .line_mask(line_mask), .line_read_mask(line_read_mask),
            .line_wdata(line_wdata), .line_rdata(line_rdata)
        );
    end else begin : no_accelerator
        assign gpu_finished = 1'b0;
        assign line_valid = 1'b0;
        assign line_write = 1'b0;
        assign line_addr = '0;
        assign line_mask = '0; assign line_read_mask = '0;
        for (genvar i = 0; i < 16; i++) assign line_wdata[i] = '0;
    end
    // The FIR ROM writes four consecutive groups of 131 samples and four taps.
    // Only substitute these initialization stores. MMIO and marker data stay intact.
`ifdef FIR_INPUT
    assign consume = cpu_valid && cpu_ready && cpu_write && cpu_addr < 32'h1000;
    wire [31:0] store_data = cpu_addr < 32'h1000 ? {16'b0,preload} : cpu_wdata;
`else
    wire [31:0] store_data = cpu_wdata;
`endif
    if (CPU_ONLY) begin : scalar_memory
        scalar_sram memory (
            .clk(clk), .reset(reset), .valid(cpu_valid && !control), .write(cpu_write),
            .addr(cpu_addr), .wdata(cpu_wdata), .ready(ram_ready), .rsp(ram_rsp),
            .rdata(ram_rdata), .fault(fault)
        );
    end else if (SPLIT) begin : separate_memories
        split_sram #(.DMA(DMA)) memory (
`ifdef UMA_AXI_MONITOR
            .dma_word(dma_word),
`endif
            .command(dma_control && cpu_write && cpu_valid && cpu_ready), .reg_index(cpu_addr[3:2]), .dma_status(dma_status),
            .clk(clk), .reset(reset), .fault(fault),
            .cpu_valid(cpu_valid && !control), .cpu_write(cpu_write),
            .cpu_addr(cpu_addr), .cpu_wdata(store_data), .cpu_ready(ram_ready),
            .cpu_rsp(ram_rsp), .cpu_rdata(ram_rdata),
            .gpu_valid(line_valid && busy), .gpu_write(line_write),
            .gpu_addr(memory_line), .gpu_mask(line_mask), .gpu_wdata(line_wdata),
            .gpu_ready(line_ready), .gpu_rsp(line_rsp), .gpu_rdata(line_rdata)
        );
    end else begin : unified_memory
        shared_sram #(.BANK_MODE(BANK_MODE)) memory (
            .clk(clk), .reset(reset), .fault(fault),
            .cpu_valid(cpu_valid && !control), .cpu_write(cpu_write),
            .cpu_addr(cpu_addr), .cpu_wdata(store_data), .cpu_ready(ram_ready),
            .cpu_rsp(ram_rsp), .cpu_rdata(ram_rdata),
            .gpu_valid(line_valid && busy), .gpu_write(line_write),
            .gpu_addr(memory_line), .gpu_mask(BANK_MODE==2 && !line_write ? line_read_mask : line_mask), .gpu_wdata(line_wdata),
            .gpu_ready(line_ready), .gpu_rsp(line_rsp), .gpu_rdata(line_rdata)
        );
    end
endmodule
