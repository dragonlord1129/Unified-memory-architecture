# Analyze exactly the routed cells and nets. No new placement or routing.
set_param general.maxThreads 1
if {![llength [get_projects -quiet]]} {open_checkpoint routed.dcp}
create_clock -name sys_clk -period 40.000 -waveform {0 20} [get_ports clk]
report_timing_summary -delay_type min_max -file timing25.rpt
report_pulse_width -file pulse25.rpt
puts "STREAM_RETIMED 25 MHz"
