# Fixed routed implementation: re-time the same physical circuit as the clock changes.
open_checkpoint routed.dcp
set fd [open clock_sweep.csv w]
puts $fd "mhz,setup_ns,hold_ns"
proc check_freq {freq} {
    global fd
    create_clock -name sys_clk -period [expr {1000./$freq}] [get_ports clk]
    set c [get_clocks sys_clk]
    set setup [get_property SLACK [get_timing_paths -from $c -to $c -delay_type max -max_paths 1]]
    set hold [get_property SLACK [get_timing_paths -from $c -to $c -delay_type min -max_paths 1]]
    puts $fd "$freq,$setup,$hold"
    return [expr {$setup>=0 && $hold>=0}]
}
set lo 25
set hi 250
if {![check_freq $lo] || [check_freq $hi]} {error "Frequency range does not bracket closure"}
while {$hi-$lo>1} {
    set mid [expr {($hi+$lo)/2}]
    if {[check_freq $mid]} {set lo $mid} else {set hi $mid}
}
puts "CLOSURE_BRACKET $lo $hi MHz"
close $fd
