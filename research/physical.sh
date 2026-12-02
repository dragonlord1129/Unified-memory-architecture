#!/usr/bin/env bash
# Run after sourcing Vivado settings64.sh. Select one experiment per invocation.
set -euo pipefail
src=$(cd "$(dirname "$0")" && pwd)
out=$(realpath -m "${1:?output directory required}")
case_name=${2:?use xc7, k24_uma, k24_split or k24_scalar}
mkdir -p "$out/$case_name"
exec 9>"$out/.vivado-build.lock"
flock 9
cd "$out/$case_name"
args=()
case "$case_name" in
    xc7) part=xc7z020clg400-1; mhz=105 ;;
    k24_uma|k24_split|k24_scalar)
        part=xck24-ubva530-2LV-c
        mhz=100
        mode=${case_name#k24_}
        PYTHONPATH="$src" python3 - "$PWD/images" "$mode" <<'PY'
from pathlib import Path
from sys import argv
from bench import images
images(Path(argv[1]), 'add', 16, argv[2])
PY
        args=("$mode" "$PWD/images") ;;
    *) exit 2 ;;
esac
vivado -mode batch -nojournal -log build.log -source "$src/route.tcl" -tclargs "$part" "$mhz" uma_soc "${args[@]}"
vivado -mode batch -nojournal -log sweep.log -source "$src/clock_sweep.tcl"
