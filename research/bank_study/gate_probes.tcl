open_vcd probes.vcd
foreach n {clk_IBUF_BUFG cpu_addr cpu_write cpu_wdata ram_rsp busy done fault} {
    log_vcd [get_objects /gate_tb/dut/$n]
}
foreach n {RD_W ResultW} {log_vcd [get_objects /gate_tb/dut/cpu/$n]}
run 12 us
close_vcd
quit
