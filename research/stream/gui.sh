#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
mode=${1:?uma, serial or overlap}
case $mode in uma|serial|overlap) ;; *) exit 2;; esac
out="$PWD/build/stream/k24_100/$mode"
mkdir -p "$out"
exec 9>"$out/route.lock"
flock 9
stage=$(mktemp -d)
mkdir -p "$out" "$stage/research" "$stage/$mode"
cp -r rtl "$stage/"
cp research/route.tcl "$stage/research/"
cp research/stream/{gui,retime}.tcl "$stage/"
cp build/stream/demo/"$mode-1"/*.hex "$stage/$mode/"
cd "$stage/$mode"
echo "$PWD" > "$out/stage"
trap 'cp -a "$PWD/." "$out/"' EXIT
export STREAM_THREADS=${STREAM_THREADS:-1}
export OMP_NUM_THREADS=$STREAM_THREADS
nice -n 2 "${VIVADO:-vivado}" -mode gui -source ../gui.tcl -log gui.log -journal gui.jou
grep -q '^STREAM_ROUTED' gui.log
