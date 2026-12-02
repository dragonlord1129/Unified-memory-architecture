// Equal-capacity baseline: 8 KiB host + 8 KiB device, with a CPU copy aperture.
module split_sram (
    input clk, reset,
    input cpu_valid, cpu_write,
    input [31:0] cpu_addr, cpu_wdata,
    output cpu_ready,
    output wire cpu_rsp,
    output [31:0] cpu_rdata,
    input gpu_valid, gpu_write,
    input [15:0] gpu_addr, gpu_mask,
    input [31:0] gpu_wdata [0:15],
    output gpu_ready,
    output wire gpu_rsp,
    output wire [31:0] gpu_rdata [0:15],
    output wire fault
);
    wire device = cpu_addr >= 32'h2000 && cpu_addr < 32'h4000;
    wire host_ready, host_rsp, host_fault, dev_ready, dev_rsp, dev_fault;
    wire [31:0] host_data, dev_data;
    assign cpu_ready = device ? dev_ready : host_ready;
    assign cpu_rsp = host_rsp || dev_rsp;
    assign cpu_rdata = dev_rsp ? dev_data : host_data;
    assign fault = host_fault || dev_fault;
    scalar_sram #(.WORDS(2048)) host (
        .clk(clk), .reset(reset), .valid(cpu_valid && !device), .write(cpu_write),
        .addr(cpu_addr), .wdata(cpu_wdata), .ready(host_ready), .rsp(host_rsp),
        .rdata(host_data), .fault(host_fault)
    );
    shared_sram #(.WORDS(2048)) accelerator (
        .clk(clk), .reset(reset), .cpu_valid(cpu_valid && device), .cpu_write(cpu_write),
        .cpu_addr(cpu_addr - 32'h2000), .cpu_wdata(cpu_wdata), .cpu_ready(dev_ready),
        .cpu_rsp(dev_rsp), .cpu_rdata(dev_data), .gpu_valid(gpu_valid), .gpu_write(gpu_write),
        .gpu_addr(gpu_addr), .gpu_mask(gpu_mask), .gpu_wdata(gpu_wdata), .gpu_ready(gpu_ready),
        .gpu_rsp(gpu_rsp), .gpu_rdata(gpu_rdata), .fault(dev_fault)
    );
endmodule
