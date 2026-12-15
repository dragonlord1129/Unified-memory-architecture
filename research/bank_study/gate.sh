#!/usr/bin/env bash
set -euo pipefail
root=$(git rev-parse --show-toplevel)
src="$root/research/bank_study"
vivado_root=$(dirname "$(dirname "$(command -v vivado)")")
out="$root/build/bank_gate/precise"
mkdir -p "$out"
cd "$out"
vivado -mode batch -nojournal -log export.log -source "$src/export_timing.tcl" -tclargs "$root/build/bank_physical/precise/routed.dcp"
PYTHONPATH="$root/research" python3 -c 'from firmware import oracle; print("\n".join(f"{x:08x}" for x in oracle("add",16)))' > gold.hex
xvlog timing.v "$vivado_root/data/verilog/src/glbl.v"
xvlog -sv "$src/gate_tb.sv"
xelab -L simprims_ver -L unisims_ver -L secureip --mt 2 --debug typical --transport_int_delays --pulse_r 0 --pulse_int_r 0 --timescale 1ns/1ps --sdfmax /gate_tb/dut=timing.sdf work.gate_tb work.glbl -s routed
cp "$src/gate_probes.tcl" .
xsim routed -tclbatch gate_probes.tcl | tee gate.log
python3 "$src/gate_trace.py" probes.vcd gold.hex | tee gate_verdict.txt
