#!/usr/bin/env bash
# Run in the XC7 output directory containing timing.v, timing.sdf and routed.dcp.
set -euo pipefail
src=$(cd "$(dirname "$0")" && pwd)
: "${XILINX_VIVADO:?Source Vivado settings64.sh first}"
xvlog timing.v "$XILINX_VIVADO/data/verilog/src/glbl.v"
xvlog -sv "$src/timing_tb.sv"
xelab -L simprims_ver -L unisims_ver -L secureip --mt 2 --debug typical --transport_int_delays --pulse_r 0 --pulse_int_r 0 --timescale 1ns/1ps \
  --sdfmax /timing_tb/dut=timing.sdf work.timing_tb work.glbl -s timing_sim
cp "$src/activity.tcl" ./activity.tcl
xsim timing_sim -tclbatch activity.tcl | tee timing_sim.log
grep -q TIMING_PASS timing_sim.log
vivado -mode batch -nojournal -log power.log -source "$src/power.tcl"
