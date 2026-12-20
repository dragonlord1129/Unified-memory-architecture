start_gui
if {[catch {
set_param general.maxThreads 1
open_vcd probes.vcd
foreach n {clk_IBUF_BUFG busy done fault cpu/RD_W cpu/ResultW} {
    set signal [get_objects /gate_tb/dut/$n]
    log_vcd $signal
    add_wave $signal
}
run 201000 ns
close_vcd
save_wave_config fir.wcfg
} reason]} {puts "STREAM_SIM_ERROR $reason"; exit 1}
exit
