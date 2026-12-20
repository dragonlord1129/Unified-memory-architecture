#!/usr/bin/env bash
set -euo pipefail
root=$(git rev-parse --show-toplevel)
src="$root/research/bank_study"
vivado_root=$(dirname "$(dirname "$(command -v vivado)")")
mode=${GATE_MODE:-precise}
case "$mode" in
    precise|uma) cycles=60 ;;
    dma|split_sram_bram) cycles=219 ;;
    *) exit 2 ;;
esac
out="$root/build/bank_gate/${DCP:+esl-}$mode"
mkdir -p "$out"
cd "$out"
if [[ ${REUSE_SNAPSHOT:-0} != 1 ]]; then
    vivado -mode batch -nojournal -log export.log -source "$src/export_timing.tcl" -tclargs "${DCP:-$root/build/bank_physical/$mode/routed.dcp}"
    PYTHONPATH="$root/research" python3 -c 'from firmware import oracle; print("\n".join(f"{x:08x}" for x in oracle("add",16)))' > gold.hex
    xvlog timing.v "$vivado_root/data/verilog/src/glbl.v"
    xvlog -sv -d "JOB_CYCLES=$cycles" "$src/gate_tb.sv"
    # Preserve the original pulse-to-X thresholds unless explicitly testing transport.
    pulse_error=100
    if [[ ${TRANSPORT_PULSES:-0} == 1 ]]; then pulse_error=0; fi
    xelab -L simprims_ver -L unisims_ver -L secureip --mt 2 --debug typical --transport_int_delays --pulse_r 0 --pulse_int_r 0 --pulse_e "$pulse_error" --pulse_int_e "$pulse_error" --timescale 1ns/1ps --sdfmax /gate_tb/dut=timing.sdf work.gate_tb work.glbl -s routed
    grep -q "SDF backannotation was successful" xelab.log
    cp "$src/gate_probes.tcl" .
fi
# Invalidate the previous verdict even if XSim exits before producing probes.
: > gate_verdict.txt
: > probes.vcd
xsim routed -tclbatch gate_probes.tcl 2>&1 | tee gate.log
if grep -Eiq "Timing violation|violation detected|^ERROR:" gate.log; then exit 1; fi
python3 "$src/gate_trace.py" probes.vcd gold.hex --cycles "$cycles" | tee gate_verdict.txt
