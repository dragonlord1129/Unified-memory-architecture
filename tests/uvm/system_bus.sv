`timescale 1ns/1ps
interface system_bus(input logic clk);
    logic reset = 1;
    wire busy, done, fault, cpu_fire, cpu_write, cpu_rsp;
    wire gpu_fire, gpu_write, gpu_rsp, contend;
    wire [31:0] cpu_addr, cpu_wdata, cpu_rdata;
    wire [15:0] gpu_addr, gpu_mask;
    wire [511:0] gpu_wdata, gpu_rdata;
endinterface
