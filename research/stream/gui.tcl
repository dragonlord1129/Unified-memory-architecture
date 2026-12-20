# Non-project GUI flow, one synchronous run and bounded Vivado workers.
set_param general.maxThreads $::env(STREAM_THREADS)
puts "STREAM_THREADS [get_param general.maxThreads]"
set here [pwd]
set argv [list xck24-ubva530-2LV-c 100 uma_soc [expr {[file tail $here] eq "uma" ? "uma" : "dma"}] $here based_launch]
if {[catch {
    source ../research/route.tcl
    write_verilog -mode timesim -sdf_anno false -force timing.v
    write_sdf -force timing.sdf
} reason]} {
    puts "STREAM_ERROR $reason"
    puts $::errorInfo
    exit 1
}
puts "STREAM_ROUTED $here"
exit
