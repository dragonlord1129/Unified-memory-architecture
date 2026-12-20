# Reuse one elaborated snapshot for all points on the same physical route.
# The only overridden signal is the testbench clock.
set half 5000
if {[info exists ::env(HALF_PS)]} {set half $::env(HALF_PS)}
if {$half != 5000} {
    add_force /gate_tb/clk {0 0ps} [list 1 ${half}ps] -repeat_every [expr {2*$half}]ps
}
open_vcd probes.vcd
foreach n {clk_IBUF_BUFG busy done fault} {
    log_vcd [get_objects /gate_tb/dut/$n]
}
foreach n {RD_W ResultW} {log_vcd [get_objects /gate_tb/dut/cpu/$n]}
run [expr {2400*$half}] ps
close_vcd
quit
