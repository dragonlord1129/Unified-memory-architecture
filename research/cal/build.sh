#!/usr/bin/env bash
set -eu
cd "$(dirname "$0")/../.."
mkdir -p build/cal
stage=$(mktemp -d)
export stage
trap 'rm -rf "$stage"' EXIT
build_cal() {
 local m=$1 g=$2 d=$3
 local dir="build/cal/$1-$2-$3"
 mkdir -p "$dir"
 verilator --binary --timing -j 2 -Wno-fatal --top-module cal_tb \
   -GMODE="$m" -GGAP="$g" -GPACE="$d" --Mdir "$stage/$m-$g-$d" \
   rtl/*.sv rtl/{cpu,gpu}/*.v rtl/gpu/*.sv research/cal/cal_tb.sv >"$dir.log" 2>&1 ||
   { tail -30 "$dir.log"; return 1; }
 cp "$stage/$m-$g-$d/Vcal_tb" "$dir/"
}
export -f build_cal
for g in 0 1 2 4; do
 for m in 0 1 2; do echo "$m $g 0"; done
 echo "2 $g 5"
done | xargs -P 4 -n3 bash -c 'build_cal "$@"' _
