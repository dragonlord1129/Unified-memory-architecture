# Run in an empty output directory. Source RTL and firmware from the checkout.
set out [pwd]
set root [file dirname [file dirname [file normalize [info script]]]]
lassign $argv part mhz top
cd $root
set_param general.maxThreads 2
foreach pattern {rtl/cpu/*.v rtl/gpu/*.v rtl/gpu/*.sv rtl/*.sv research/*.sv} {
    foreach f [glob -nocomplain $pattern] {
        if {![string match "*_tb.sv" $f]} {read_verilog -sv $f}
    }
}
set x [open $out/clock.xdc w]
puts $x "create_clock -name sys_clk -period [expr {1000./$mhz}] \[get_ports clk\]"
close $x
read_xdc [list $out/clock.xdc]
set options {}
# Optional matched-baseline firmware directory and design architecture.
if {[llength $argv] == 5} {
    lassign [lrange $argv 3 4] mode images
    if {$mode ni {uma split scalar dma conservative precise}} {error "unknown architecture $mode"}
    foreach {k v} [list CPU_IMAGE "\"$images/cpu.hex\"" GPU_IMAGE "\"$images/gpu.hex\""             DMA [expr {$mode eq "dma"}] BANK_MODE [expr {$mode eq "precise" ? 2 : $mode eq "conservative" ? 1 : 0}] SPLIT [expr {$mode in {split dma}}] CPU_ONLY [expr {$mode eq "scalar"}]] {
        lappend options -generic "$k=$v"
    }
}
synth_design -top $top -part $part -flatten_hierarchy rebuilt {*}$options
cd $out
opt_design
place_design
phys_opt_design
route_design
report_route_status -file $out/route.rpt
report_drc -file $out/drc.rpt
report_utilization -file $out/area.rpt
report_timing_summary -file $out/timing.rpt
write_checkpoint -force $out/routed.dcp
if {$top eq "uma_soc" && [string match xc7* $part]} {
    write_verilog -mode timesim -sdf_anno false -force $out/timing.v
    write_sdf -force $out/timing.sdf
}
