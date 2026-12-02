run all
if {[get_value /timing_tb/busy] ne "1"} {error "GPU start was not observed"}
open_saif active.saif
log_saif [get_objects -r /timing_tb/dut/*]
run all
close_saif
if {[get_value /timing_tb/done] ne "1"} {error "GPU completion was not observed"}
run all
quit
