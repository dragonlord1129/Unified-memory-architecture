module uma_soc #(
    parameter CPU_IMAGE = "programs/cpu_add.hex",
    parameter GPU_IMAGE = "programs/gpu_add.hex"
)(
    input clk, reset,
    output reg busy, done,
    output fault
);
    wire cpu_valid, cpu_write, cpu_ready, cpu_rsp;
    wire [31:0] cpu_addr, cpu_wdata, cpu_rdata;
    pipeline_top #(.MEMFILE(CPU_IMAGE)) cpu (
        .clk(clk), .rst(!reset), .req_valid(cpu_valid), .req_write(cpu_write),
        .req_addr(cpu_addr), .req_wdata(cpu_wdata), .req_ready(cpu_ready),
        .rsp_valid(cpu_rsp), .rsp_data(cpu_rdata)
    );

    wire control = cpu_addr == 32'h4000 || cpu_addr == 32'h4004;
    wire ram_ready, ram_rsp;
    wire [31:0] ram_rdata;
    reg control_rsp;
    reg [31:0] control_data;
    wire gpu_finished;
    assign cpu_ready = control ? !reset && !control_rsp : ram_ready;
    assign cpu_rsp = control_rsp || ram_rsp;
    assign cpu_rdata = control_rsp ? control_data : ram_rdata;
    always @(posedge clk) begin
        control_rsp <= cpu_valid && control && cpu_ready;
        if (reset) begin
            busy <= 0;
            done <= 0;
        end else begin
            if (busy && gpu_finished) begin
                busy <= 0;
                done <= 1;
            end
            if (cpu_valid && control && cpu_ready) begin
                control_data <= cpu_addr == 32'h4004 ? {30'b0,done,busy} : 0;
                if (cpu_write && cpu_addr == 32'h4000 && cpu_wdata == 1 && !busy) begin
                    busy <= 1;
                    done <= 0;
                end
            end
        end
    end

    wire line_valid, line_write, line_ready, line_rsp;
    wire [15:0] line_addr, line_mask;
    wire [31:0] line_wdata [0:15], line_rdata [0:15];
    gpu_top #(.MEMFILE(GPU_IMAGE)) gpu (
        .clk(clk), .rst(reset || !busy), .done(gpu_finished),
        .line_valid(line_valid), .line_write(line_write), .line_ready(line_ready),
        .line_rsp_valid(line_rsp), .line_addr(line_addr), .line_mask(line_mask),
        .line_wdata(line_wdata), .line_rdata(line_rdata)
    );
    shared_sram memory (
        .clk(clk), .reset(reset), .fault(fault),
        .cpu_valid(cpu_valid && !control), .cpu_write(cpu_write),
        .cpu_addr(cpu_addr), .cpu_wdata(cpu_wdata), .cpu_ready(ram_ready),
        .cpu_rsp(ram_rsp), .cpu_rdata(ram_rdata),
        .gpu_valid(line_valid && busy), .gpu_write(line_write),
        .gpu_addr(line_addr), .gpu_mask(line_mask), .gpu_wdata(line_wdata),
        .gpu_ready(line_ready), .gpu_rsp(line_rsp), .gpu_rdata(line_rdata)
    );
endmodule
