#!/usr/bin/env bash
# Matched clean polling and a fixed 100 MHz route target on K24.
set -eu
root=$(git rev-parse --show-toplevel)
stage=$(mktemp -d)
mkdir -p "$stage/research"
cp -r "$root/rtl" "$stage/"
cp "$root/research/route.tcl" "$stage/research/"
for mode in "$@"; do
    case "$mode" in uma|precise|dma|split_sram_bram|conservative|split|scalar) ;; *) exit 2;; esac
    out="${PHYSICAL_DIR:-$root/build/bank_physical}/$mode"
    mkdir -p "$out"
    (mkdir "$stage/$mode"
    cd "$stage/$mode"
    trap 'cp -a "$stage/$mode/." "$out/"' EXIT
    PYTHONPATH="$root/research" python3 - "$mode" <<'PY'
import sys
from pathlib import Path
from firmware import cpu,gpu
Path('cpu.hex').write_text(cpu('add',16,("dma" if sys.argv[1]=="split_sram_bram" else sys.argv[1]),policy='status'))
Path('gpu.hex').write_text(gpu('add',16))
PY
    "${VIVADO:-vivado}" -mode batch -nojournal -log route.log -source "$stage/research/route.tcl" -tclargs xck24-ubva530-2LV-c 100 uma_soc "$mode" "$PWD"
    "${VIVADO:-vivado}" -mode batch -nojournal -log sweep.log -source "$root/research/clock_sweep.tcl")
done
