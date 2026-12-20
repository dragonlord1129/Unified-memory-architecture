#!/usr/bin/env bash
# Restart a completed elaboration after an interrupted simulation.
set -euo pipefail
cd "$(dirname "$0")/../.."
root=$PWD
mode=$1
case $mode in uma) cycles=2839;; serial) cycles=5143;; overlap) cycles=3603;; *) exit 2;; esac
dir="$root/build/stream/k24_100/$mode"
exec 8>"$dir/replay.lock"
flock -n 8 || exit 0
if [[ -s "$dir/gate_verdict.txt" ]] && grep -q "GATE_TRACE_PASS 512 .* $cycles marker" "$dir/gate_verdict.txt"; then exit 0; fi
cd "$(cat "$dir/sim_stage")"
test -x xsim.dir/routed/xsimk
for f in timing.v timing.sdf gold.hex; do cmp "$f" "$dir/$f"; done
grep -q 'SDF backannotation was successful' xelab.log
for f in probes.vcd xsim.log gate.log routed.wdb fir.wcfg; do
    if [ -f "$f" ]; then mv "$f" "$f.$(date +%s).partial"; fi
done
trap 'cp -a "$PWD/." "$dir/"' EXIT
xsim routed -tclbatch sim_gui.tcl 2>&1 | tee gate.log
grep -q "GATE_PASS 512 verified outputs and $cycles marker-to-marker cycles" xsim.log
if grep -Ei 'Timing violation|violation detected|^ERROR:|^Fatal:' xsim.log gate.log; then exit 1; fi
python3 "$root/research/bank_study/gate_trace.py" probes.vcd gold.hex --cycles "$cycles" | tee gate_verdict.txt
