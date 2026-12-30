#!/usr/bin/env bash
set -eu
cd "$(dirname "$0")/../../.."
tag=$1
out="$PWD/build/v5/$tag"
mkdir -p "$out"
stage=$(mktemp -d /tmp/uma5-XXXXXX)
echo "$stage" > "$out/stage"
python3 -B research/cal/v5/overlay.py "$tag" "$stage"
mkdir -p "$out/inputs"
cp -r "$stage"/{src,*.hex,design.json} "$out/inputs/"
cd "$stage"
export UMA_MODE=dual
"${VIVADO:-vivado}" -mode batch -source src/kd240.tcl > console.log 2>&1 || { tail -30 console.log; exit 1; }
cp uma.bit uma.hwh route.rpt timing.rpt drc.rpt utilization.rpt design.json console.log "$out/"
echo "$tag routed"
