#!/bin/bash
set -eu
cd "$(dirname "$0")/../../.."
out="$PWD/build/v6/$1"
python3 -B research/cal/v6/expected.py "$1"
stage=$(cat "$out/stage")
if [[ ! -d $stage ]]; then
    if [[ -d $out/inputs ]]; then stage="$out/inputs"; else stage="$out/regenerated"; fi
fi
test -d "$stage/src"
tmp=$(mktemp -d /tmp/check6-XXXXXX)
cp -r "$stage"/{src,*.hex} "$tmp/"
cd "$tmp"
sed -i 's/i<(SPLIT ? 2 : 8)/i<2/' src/axi_tb.sv
for split in 0 1; do
    log="$out/axi-$split.log"
    verilator --binary --timing -j 2 -Wno-fatal --top-module axi_tb -GSPLIT="$split" -DFIR_DUAL -DUMA_AXI_MONITOR -DK24_DMA_REQUEST_DATA -DCAL_MONITOR src/rtl/*.sv src/rtl/{cpu,gpu}/*.v src/rtl/gpu/*.sv src/{uma_axi,axi_tb}.sv > "$log" 2>&1 || { tail "$log"; exit 1; }
    obj_dir/Vaxi_tb >> "$log" 2>&1 || { tail "$log"; exit 1; }
    grep CAL_AXI_PASS "$log"
done
