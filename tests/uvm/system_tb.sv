`timescale 1ns/1ps
module system_tb;
    import uvm_pkg::*;
    import system_tests::*;
    bit clk;
    always #5 clk = !clk;
    system_bus bus(clk);
    uma_soc #(.CPU_IMAGE("cpu.hex"), .GPU_IMAGE("gpu.hex")) dut (
        .clk(clk), .reset(bus.reset), .busy(bus.busy), .done(bus.done), .fault(bus.fault)
    );
    assign bus.cpu_fire = dut.cpu_valid && dut.cpu_ready;
    assign bus.cpu_write = dut.cpu_write;
    assign bus.cpu_addr = dut.cpu_addr;
    assign bus.cpu_wdata = dut.cpu_wdata;
    assign bus.cpu_rdata = dut.cpu_rdata;
    assign bus.cpu_rsp = dut.cpu_rsp;
    assign bus.gpu_fire = dut.busy && dut.line_valid && dut.line_ready;
    assign bus.gpu_addr = dut.line_addr;
    assign bus.gpu_write = dut.line_write;
    assign bus.gpu_mask = dut.line_mask;
    assign bus.gpu_rsp = dut.line_rsp;
    assign bus.contend = dut.cpu_valid && !dut.control && dut.busy && dut.line_valid;
    for (genvar i=0; i<16; i++) begin
        assign bus.gpu_wdata[32*i+:32] = dut.line_wdata[i];
        assign bus.gpu_rdata[32*i+:32] = dut.line_rdata[i];
    end
    initial begin
        uvm_config_db#(virtual system_bus)::set(null, "*", "bus", bus);
        run_test("system_test");
    end
endmodule
