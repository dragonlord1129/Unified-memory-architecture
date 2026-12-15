open_checkpoint [lindex $argv 0]
write_verilog -force -mode timesim -sdf_anno false timing.v
write_sdf -force timing.sdf
