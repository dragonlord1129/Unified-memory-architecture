# Run via build.sh in an isolated build directory.
set here [pwd]
set_param general.maxThreads 1
create_project uma ./project -part xck24-ubva530-2LV-c
set_property board_part xilinx.com:kd240_som:part0:1.1 [current_project]
set_property board_connections {som240_1_connector xilinx.com:kd240_carrier:som240_1_connector:* som40_2_connector xilinx.com:kd240_carrier:som40_2_connector:*} [current_project]
set split [expr {$::env(UMA_MODE) ne "uma"}]
set dual [expr {$::env(UMA_MODE) in {dual optical}}]
set defines {UMA_AXI_MONITOR}
if {$::env(UMA_MODE) eq "optical"} {lappend defines FIR_INPUT}
if {$dual} {lappend defines FIR_DUAL}
if {$split} {lappend defines K24_DMA_REQUEST_DATA}
set_property verilog_define $defines [current_fileset]
set rtl [glob src/rtl/cpu/*.v src/rtl/gpu/*.v src/rtl/gpu/*.sv src/rtl/*.sv src/uma_axi.sv]
add_files -norecurse $rtl
set_property file_type SystemVerilog [get_files $rtl]
# Use a plain Verilog module reference for IP Integrator.
set f [open src/uma_axi.sv]; set body [read $f]; close $f
set ports [string range $body [string first {    (* X_INTERFACE_PARAMETER} $body] [expr {[string first ");" $body]-1}]]
set ports [string map {{output reg} {output wire}} $ports]
if {$dual} {
    set split 0
    set ports [string map {ASSOCIATED_BUSIF\ S_AXI ASSOCIATED_BUSIF\ s_axi} $ports]
}
set f [open src/uma_peripheral.v w]
puts $f "module uma_peripheral(\n$ports);"
puts $f "uma_axi #(.SPLIT($split),.CPU_IMAGE(\"$here/cpu.hex\"),.GPU_IMAGE(\"$here/gpu.hex\")) core ("
set wires {}
foreach sig [regexp -all -inline {s_axi_[a-z0-9]+} $ports] {lappend wires ".${sig}($sig)"}
puts $f [join [lsort -unique $wires] ",\n"]
puts $f ");\nendmodule"
close $f
add_files -norecurse src/uma_peripheral.v
if {$dual} {
    set f [open src/uma_peripheral.v]; set wrapper [read $f]; close $f
    set f [open src/dma_peripheral.v w]
    puts $f [string map {uma_peripheral dma_peripheral .SPLIT(0) .SPLIT(1) /cpu.hex /dma_cpu.hex} $wrapper]
    close $f
    add_files -norecurse src/dma_peripheral.v
}
update_compile_order -fileset sources_1
create_bd_design system
set ps [create_bd_cell -type ip -vlnv xilinx.com:ip:zynq_ultra_ps_e:* zynq_ultra_ps_e_0]
apply_bd_automation -rule xilinx.com:bd_rule:zynq_ultra_ps_e -config {apply_board_preset "1"} $ps
set_property -dict [list CONFIG.PSU__USE__M_AXI_GP0 1 CONFIG.PSU__USE__M_AXI_GP1 0 \
 CONFIG.PSU__CRL_APB__PL0_REF_CTRL__FREQMHZ 100 CONFIG.PSU__TTC0__WAVEOUT__ENABLE 1 \
 CONFIG.PSU__TTC0__WAVEOUT__IO EMIO] $ps
# Mirror the KD240 starter design's TTC0 fan PWM and board constraints.
set fan [create_bd_cell -type inline_hdl -vlnv xilinx.com:inline_hdl:ilslice:* fan_pwm]
set_property -dict [list CONFIG.DIN_WIDTH 3 CONFIG.DIN_FROM 2 CONFIG.DIN_TO 2 CONFIG.DOUT_WIDTH 1] $fan
create_bd_port -dir O -from 0 -to 0 fan_en_b
connect_bd_net [get_bd_pins $ps/emio_ttc0_wave_o] [get_bd_pins fan_pwm/Din]
connect_bd_net [get_bd_pins fan_pwm/Dout] [get_bd_ports fan_en_b]
set f [open kd240.xdc w]
puts $f {set_property -dict {PACKAGE_PIN G12 IOSTANDARD LVCMOS33 SLEW SLOW DRIVE 4} [get_ports fan_en_b]}
close $f
add_files -fileset constrs_1 kd240.xdc
set sc [create_bd_cell -type ip -vlnv xilinx.com:ip:smartconnect:* axi_sc]
set_property -dict [list CONFIG.NUM_SI 1 CONFIG.NUM_MI [expr {$dual?2:1}]] $sc
set rst [create_bd_cell -type ip -vlnv xilinx.com:ip:proc_sys_reset:* rst_100m]
set ip [create_bd_cell -type module -reference uma_peripheral uma_0]
puts "UMA INTERFACES [get_bd_intf_pins uma_0/*]"
connect_bd_intf_net [get_bd_intf_pins $ps/M_AXI_HPM0_FPD] [get_bd_intf_pins axi_sc/S00_AXI]
connect_bd_intf_net [get_bd_intf_pins axi_sc/M00_AXI] [get_bd_intf_pins uma_0/S_AXI]
connect_bd_net [get_bd_pins $ps/pl_clk0] [get_bd_pins $ps/maxihpm0_fpd_aclk] [get_bd_pins axi_sc/aclk] [get_bd_pins rst_100m/slowest_sync_clk] [get_bd_pins uma_0/s_axi_aclk]
connect_bd_net [get_bd_pins $ps/pl_resetn0] [get_bd_pins rst_100m/ext_reset_in]
connect_bd_net [get_bd_pins rst_100m/peripheral_aresetn] [get_bd_pins uma_0/s_axi_aresetn] [get_bd_pins axi_sc/aresetn]
assign_bd_address -offset 0xA0000000 -range 4K -target_address_space [get_bd_addr_spaces $ps/Data] [get_bd_addr_segs uma_0/S_AXI/*]
if {$dual} {
    create_bd_cell -type module -reference dma_peripheral dma_0
    connect_bd_intf_net [get_bd_intf_pins axi_sc/M01_AXI] [get_bd_intf_pins dma_0/s_axi]
    connect_bd_net [get_bd_pins $ps/pl_clk0] [get_bd_pins dma_0/s_axi_aclk]
    connect_bd_net [get_bd_pins rst_100m/peripheral_aresetn] [get_bd_pins dma_0/s_axi_aresetn]
    assign_bd_address -offset 0xA0001000 -range 4K -target_address_space [get_bd_addr_spaces $ps/Data] [get_bd_addr_segs dma_0/s_axi/*]
}
validate_bd_design
if {[get_property CONFIG.C_EXT_RESET_HIGH $rst] != 0} {error "Expected active-low PS reset"}
save_bd_design
set bd [get_files system.bd]
set_property synth_checkpoint_mode None $bd
generate_target all $bd
add_files -norecurse [make_wrapper -files $bd -top]
set_property top system_wrapper [current_fileset]
update_compile_order -fileset sources_1
write_bd_tcl system.tcl
synth_design -top system_wrapper -part xck24-ubva530-2LV-c -flatten_hierarchy rebuilt
write_checkpoint synth.dcp
set_param general.maxThreads 4
opt_design
if {$split || $dual} {place_design -directive AltSpreadLogic_high} else {place_design}
phys_opt_design
route_design
write_checkpoint routed.dcp
report_timing_summary -delay_type min_max -file timing.rpt
report_route_status -file route.rpt
report_utilization -file utilization.rpt
report_drc -file drc.rpt
foreach delay {max min} {
    set path [get_timing_paths -delay_type $delay -max_paths 1]
    if {![llength $path] || [get_property SLACK $path] < 0} {error "Timing failed: $delay"}
}
set_property BITSTREAM.GENERAL.COMPRESS TRUE [current_design]
write_bitstream uma.bit
file copy [lindex [glob project/uma.gen/sources_1/bd/system/hw_handoff/system.hwh] 0] uma.hwh
