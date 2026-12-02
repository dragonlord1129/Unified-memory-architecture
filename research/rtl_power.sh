#!/usr/bin/env bash
# Invoke in a separate output directory with a link to the XC7 routed.dcp.
set -euo pipefail
repo=$(cd "$(dirname "$0")/.." && pwd)
test -r routed.dcp
ln -sfn "$repo/programs" programs
xvlog -sv "$repo"/rtl/cpu/*.v "$repo"/rtl/gpu/*.v "$repo"/rtl/gpu/*.sv \
    "$repo"/rtl/*.sv "$repo/research/timing_tb.sv"
xelab --debug typical --timescale 1ns/1ps work.timing_tb -s rtl_activity
cp "$repo/research/activity.tcl" .
xsim rtl_activity -tclbatch activity.tcl | tee rtl_sim.log
grep -q '^TIMING_PASS' rtl_sim.log
vivado -mode batch -nojournal -log power.log -source "$repo/research/power.tcl"
