// Equal-capacity baseline: 8 KiB host + 8 KiB device, with a CPU copy aperture.
module split_sram #(parameter DMA=0, parameter PORT_GAP=0, parameter DMA_GAP=0) (
    input command, input [1:0] reg_index, output [31:0] dma_status,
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
`ifdef UMA_AXI_MONITOR
    , output wire dma_word
`endif
);
    wire device = cpu_addr >= 32'h2000 && cpu_addr < 32'h4000;
    wire host_ready, host_rsp, host_fault, dev_ready, dev_rsp, dev_fault;
    wire [31:0] host_data, dev_data;
    wire busy, to_dev, rd, wr;
    wire [31:0] ra, wa, wd;
    if(DMA) begin : engine
        copy_dma #(.DMA_GAP(DMA_GAP)) dma(.clk(clk),.reset(reset),.command(command),.reg_index(reg_index),
            .wdata(cpu_wdata),.status(dma_status),.busy(busy),.to_device(to_dev),
            .read_valid(rd),.read_ready(to_dev ? host_ready : dev_ready),
            .read_rsp(to_dev ? host_rsp : dev_rsp),.read_data(to_dev ? host_data : dev_data),
            .write_valid(wr),.write_ready(to_dev ? dev_ready : host_ready),
            .write_rsp(to_dev ? dev_rsp : host_rsp),.read_addr(ra),.write_addr(wa),.write_data(wd));
    end else begin
        assign {dma_status,busy,to_dev,rd,wr,ra,wa,wd}='0;
    end
`ifdef UMA_AXI_MONITOR
    assign dma_word = wr && (to_dev ? dev_ready : host_ready);
`endif
    assign cpu_ready = !busy && (device ? dev_ready : host_ready);
    assign cpu_rsp = !busy && (host_rsp || dev_rsp);
    assign cpu_rdata = dev_rsp ? dev_data : host_data;
    assign fault = host_fault || dev_fault;
    scalar_sram #(.WORDS(2048),.PORT_GAP(PORT_GAP)) host (
        .clk(clk), .reset(reset), .valid(busy ? (to_dev ? rd : wr) : cpu_valid && !device), .write(busy ? !to_dev : cpu_write),
        .addr(busy ? (to_dev ? ra : wa) : cpu_addr), .wdata(busy ? wd : cpu_wdata), .ready(host_ready), .rsp(host_rsp),
        .rdata(host_data), .fault(host_fault)
    );
    shared_sram #(.WORDS(2048),.PORT_GAP(PORT_GAP)) accelerator (
        .clk(clk), .reset(reset), .cpu_valid(busy ? (to_dev ? wr : rd) : cpu_valid && device), .cpu_write(busy ? to_dev : cpu_write),
        .cpu_addr(busy ? (to_dev ? wa : ra) : cpu_addr - 32'h2000), .cpu_wdata(busy ? wd : cpu_wdata), .cpu_ready(dev_ready),
        .cpu_rsp(dev_rsp), .cpu_rdata(dev_data), .gpu_valid(gpu_valid), .gpu_write(gpu_write),
        .gpu_addr(gpu_addr), .gpu_mask(gpu_mask), .gpu_wdata(gpu_wdata), .gpu_ready(gpu_ready),
        .gpu_rsp(gpu_rsp), .gpu_rdata(gpu_rdata), .fault(dev_fault)
    );
endmodule
