// Compile this file first so the legacy clock generator inherits the timescale.
`timescale 1ns/1ps
module capture_add #(
    parameter CPU_IMAGE = "programs/cpu_add.hex",
    parameter GPU_IMAGE = "programs/gpu_add.hex",
    parameter VCD_FILE = "report/waveforms/add.vcd"
);
    soc_tb #(.CPU_IMAGE(CPU_IMAGE), .GPU_IMAGE(GPU_IMAGE)) test();
    wire clk = test.clk;
    wire cpu_fire = test.dut.cpu_valid && test.dut.cpu_ready;
    wire gpu_fire = test.dut.busy && test.dut.line_valid && test.dut.line_ready;
    wire [31:0] lane3_store = test.dut.line_wdata[3];
    initial begin
        $dumpfile(VCD_FILE);
        $dumpvars(1, capture_add);
        $dumpvars(1, test.dut);
    end
    integer edge_index = 0;
    // Pre-NBA values match what each receiver samples at the rising edge.
    always @(posedge clk) if (!test.reset) begin
        edge_index = edge_index + 1;
        $display("TRACE %0d %0d %b %b %b %b %b %h %h %b %h %b %b %h %h %b %h",
          edge_index, $time, test.busy, test.done, test.fault, cpu_fire,
          test.dut.cpu_write, test.dut.cpu_addr, test.dut.cpu_wdata,
          test.dut.cpu_rsp, test.dut.cpu_rdata, gpu_fire, test.dut.line_write,
          test.dut.line_addr, test.dut.line_mask, test.dut.line_rsp, lane3_store);
    end
endmodule
