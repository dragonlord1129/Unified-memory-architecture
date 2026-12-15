lassign $argv checkpoint
open_checkpoint $checkpoint
create_clock -name sys_clk -period 10 [get_ports clk]
report_power -file vectorless.rpt
set f [open scope.txt r]
set dut [string trim [read $f]]
close $f
read_saif -strip_path $dut job.saif
report_power -verbose -file rtl_activity.rpt
