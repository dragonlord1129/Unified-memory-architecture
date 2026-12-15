#!/usr/bin/env bash
# Validated per-image activity on the same host-visible window for each route.
set -euo pipefail
root=$(git rev-parse --show-toplevel)
study="$root/research/bank_study"
vivado_root=$(dirname "$(dirname "$(command -v vivado)")")
for mode in "$@"; do
    case "$mode" in scalar|split|dma|uma|conservative|precise) ;; *) exit 2;; esac
    work="$root/build/bank_gate/jobs/$mode"
    mkdir -p "$work"
    (
    cd "$work"
    ln -sf "$root/build/bank_physical/$mode/routed.dcp" routed.dcp
    vivado -mode batch -nojournal -log export.log -source "$root/research/functional_netlist.tcl"
    PYTHONPATH="$root/research" python3 -c 'from firmware import oracle; print("\n".join(f"{x:08x}" for x in oracle("add",16)))' > gold.hex
    read -r start cycles < <(python3 - "$study/results/full.csv" "$mode" <<'PY'
import csv, sys
with open(sys.argv[1]) as f:
    case=next(c for c in csv.DictReader(f) if c['mode']==sys.argv[2] and c['kernel']=='add' and c['size']=='16' and c['policy']=='status')
print(case['pre_marker'],case['cycles'])
PY
)
    scalar=0
    if [[ "$mode" == scalar ]]; then scalar=1; fi
    xvlog routed_func.v "$vivado_root/data/verilog/src/glbl.v"
    xvlog -sv "$study/job_gate_tb.sv"
    xelab -L unisims_ver -L unimacro_ver --mt 2 --debug typical --timescale 1ns/1ps work.job_gate_tb work.glbl -s job_gate
    sed 's@/gate_tb/@/job_gate_tb/@g' "$study/gate_activity.tcl" > window.tcl
    xsim job_gate -testplusarg START=$start -testplusarg CYCLES=$cycles -testplusarg SCALAR=$scalar -tclbatch window.tcl | tee gate.log
    grep -q '^GATE_PASS ' gate.log
    echo job_gate_tb/dut > scope.txt
    vivado -mode batch -nojournal -log activity.log -source "$study/power.tcl" -tclargs routed.dcp
    )
done
