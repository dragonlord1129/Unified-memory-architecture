#!/usr/bin/env bash
# Precise-mode gate-level functional activity; no SDF in this companion run.
set -euo pipefail
root=$(git rev-parse --show-toplevel)
src="$root/research/bank_study"
vivado_root=$(dirname "$(dirname "$(command -v vivado)")")
work="$root/build/bank_gate/functional"
mkdir -p "$work"
cd "$work"
ln -sf "$root/build/bank_physical/precise/routed.dcp" routed.dcp
vivado -mode batch -nojournal -log export.log -source "$root/research/functional_netlist.tcl"
PYTHONPATH="$root/research" python3 -c 'from firmware import oracle; print("\n".join(f"{x:08x}" for x in oracle("add",16)))' > gold.hex
xvlog routed_func.v "$vivado_root/data/verilog/src/glbl.v"
xvlog -sv "$src/gate_tb.sv"
xelab -L unisims_ver -L unimacro_ver --mt 2 --debug typical --timescale 1ns/1ps work.gate_tb work.glbl -s functional
cp "$src/gate_activity.tcl" .
xsim functional -testplusarg TRACE -tclbatch gate_activity.tcl | tee gate.log
grep -q '^GATE_PASS ' gate.log
echo gate_tb/dut > scope.txt
vivado -mode batch -nojournal -log activity.log -source "$src/power.tcl" -tclargs routed.dcp
