# Run from build/fpga. Firmware filenames in the RTL are project-relative.
set root [file normalize [file join [file dirname [info script]] ..]]
set out [pwd]
set part [lindex $argv 0]
set mhz [lindex $argv 1]
if {![string is double -strict $mhz] || $mhz <= 0} {error "Invalid clock frequency"}
set_param general.maxThreads 2
cd $root
foreach dir {rtl/cpu rtl/gpu rtl} {
    foreach src [lsort [glob -nocomplain $dir/*.v $dir/*.sv]] {read_verilog -sv $src}
}
set xdc [file join $out clock.xdc]
set f [open $xdc w]
puts $f [format {create_clock -name sys_clk -period %.6f [get_ports clk]} [expr {1000.0/$mhz}]]
close $f
read_xdc [list $xdc]
synth_design -top uma_soc -part $part -flatten_hierarchy rebuilt
report_utilization -file $out/post_synth_utilization.rpt
write_checkpoint -force $out/post_synth.dcp
opt_design
place_design
route_design
report_route_status -file $out/route_status.rpt
report_utilization -file $out/post_route_utilization.rpt
report_timing_summary -delay_type min_max -report_unconstrained -file $out/timing_summary.rpt
report_drc -file $out/drc.rpt
write_checkpoint -force $out/post_route.dcp
set incomplete [get_nets -quiet -hierarchical -filter {ROUTE_STATUS == UNROUTED || ROUTE_STATUS == PARTIAL || ROUTE_STATUS == CONFLICTS}]
if {[llength $incomplete]} {error "Incomplete routing on [llength $incomplete] nets"}
foreach delay {max min} {
    set path [get_timing_paths -from [get_clocks sys_clk] -to [get_clocks sys_clk] -delay_type $delay -max_paths 1]
    if {![llength $path]} {error "No internal $delay timing paths"}
    set slack [get_property SLACK $path]
    puts "INTERNAL_TIMING $delay slack_ns=$slack"
    if {$slack < 0} {error "Timing failed ($delay)"}
}
