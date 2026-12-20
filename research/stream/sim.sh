#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
root=$PWD
mode=$1
case $mode in uma) cycles=2839;; serial) cycles=5143;; overlap) cycles=3603;; *) exit 2;; esac
dir="$root/build/stream/k24_100/$mode"
bin=$(dirname "$(command -v vivado)")
export OMP_NUM_THREADS=1
tmp=$(mktemp -d)
cd "$tmp"
echo "$tmp" > "$dir/sim_stage"
cp "$dir"/{timing.v,timing.sdf,gold.hex} .
cp "$root/research/bank_study/gate_tb.sv" "$root/research/stream/sim_gui.tcl" .
trap 'cp -a "$tmp/." "$dir/"' EXIT
test "$(wc -l <gold.hex)" = 512
# Vivado can rename the CPU writeback bus to its register-file port.
if ! sed -n "/^module pipeline_top$/,/^endmodule/p" timing.v | grep -F "wire [31:0]ResultW;" >/dev/null; then
    sed -n "/^module pipeline_top$/,/^endmodule/p" timing.v | grep -F "wire [31:0]writeData;" >/dev/null
    sed -i "s/cpu.ResultW/cpu.writeData/g" gate_tb.sv
    sed -i "s@cpu/ResultW@cpu/writeData@g" sim_gui.tcl
fi
xvlog timing.v "$bin/../data/verilog/src/glbl.v"
xvlog -sv -d "JOB_CYCLES=$cycles" -d JOB_WORDS=512 gate_tb.sv
xelab -L simprims_ver -L unisims_ver -L secureip --mt "${SIM_THREADS:-4}" --debug typical \
    --timescale 1ns/1ps --sdfmax /gate_tb/dut=timing.sdf work.gate_tb work.glbl -s routed
grep -q 'SDF backannotation was successful' xelab.log
xsim routed -tclbatch sim_gui.tcl 2>&1 | tee gate.log
grep -q "GATE_PASS 512 verified outputs and $cycles marker-to-marker cycles" xsim.log
if grep -Ei 'Timing violation|violation detected|^ERROR:|^Fatal:' xsim.log gate.log; then exit 1; fi
python3 "$root/research/bank_study/gate_trace.py" probes.vcd gold.hex --cycles "$cycles" | tee gate_verdict.txt
