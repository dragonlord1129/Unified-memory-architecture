run all
open_saif job.saif
set roots [get_scopes /*power_window*]
set dut [lindex $roots 0]/run_case/dut
set signals [get_objects -r $dut/*]
if {![llength $signals]} {error "No DUT signals found in $roots"}
set scopefile [open scope.txt w]
puts $scopefile [string trimleft $dut /]
close $scopefile
log_saif $signals
run all
close_saif
run all
quit
