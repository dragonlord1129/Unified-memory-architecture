run all
open_saif job.saif
log_saif [get_objects -r /gate_tb/dut/*]
run all
close_saif
run all
quit
