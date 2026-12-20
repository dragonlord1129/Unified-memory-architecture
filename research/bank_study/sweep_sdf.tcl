# Re-time the exact same placement/routing. Use integer ps for XSim parity.
open_checkpoint [lindex $argv 0]
foreach half [lrange $argv 1 end] {
    create_clock -name sys_clk -period [expr {2.0*$half/1000}] [get_ports clk]
    report_timing_summary -delay_type min_max -file timing_$half.rpt
}
