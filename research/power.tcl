open_checkpoint routed.dcp
create_clock -name sys_clk -period 20 [get_ports clk]
read_saif -strip_path timing_tb/dut active.saif
report_power -verbose -file annotated_power.rpt
