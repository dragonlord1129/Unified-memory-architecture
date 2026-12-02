#!/usr/bin/env bash
# Use a separate working directory containing the XC7 routed.dcp checkpoint.
set -euo pipefail
src=$(cd "$(dirname "$0")" && pwd)
: "${XILINX_VIVADO:?Source the Vivado environment first}"
vivado -mode batch -nojournal -log export.log -source "$src/functional_netlist.tcl"
xvlog routed_func.v "$XILINX_VIVADO/data/verilog/src/glbl.v"
xvlog -sv "$src/timing_tb.sv"
xelab --mt 2 --debug typical -L unisims_ver -L unimacro_ver --timescale 1ns/1ps \
    work.timing_tb work.glbl -s route_func
cp "$src/activity.tcl" .
xsim route_func -tclbatch activity.tcl | tee netlist_sim.log
grep -q '^TIMING_PASS' netlist_sim.log
vivado -mode batch -nojournal -log power.log -source "$src/power.tcl"
