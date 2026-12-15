#!/usr/bin/env bash
set -euo pipefail
root=$(git rev-parse --show-toplevel)
study="$root/research/bank_study"
stage=$(mktemp -d)
for mode in "$@"; do
 case "$mode" in uma) i=0;; split) i=1;; scalar) i=2;; dma) i=3;; conservative) i=4;; precise) i=5;; *) exit 2;; esac
 out="$root/build/bank_physical/$mode"
 mkdir "$stage/$mode"
 (cd "$stage/$mode"
 trap 'cp -t "$out" *.log *.rpt 2>/dev/null || true' EXIT
 cp "$out/"{cpu,gpu}.hex .
 PYTHONPATH="$root/research" python3 -c 'from firmware import oracle;print("\n".join(f"{x:08x}" for x in oracle("add",16)))' > gold.hex
 xvlog -d STUDY_MODE=$i -sv "$root"/rtl/cpu/*.v "$root"/rtl/gpu/*.v "$root"/rtl/gpu/*.sv "$root"/rtl/*.sv "$root/research/benchmark_tb.sv" "$study/power_window.sv"
 xelab --debug typical --timescale 1ns/1ps work.power_window -s window
 cp "$study/window.tcl" window.tcl
 xsim window -testplusarg FIRST=32 -testplusarg WORDS=16 -tclbatch window.tcl > power_sim.log
 grep '^BENCH ' power_sim.log
 vivado -mode batch -nojournal -log activity.log -source "$study/power.tcl" -tclargs "$out/routed.dcp")
done
