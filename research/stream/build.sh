#!/bin/bash
set -eu
cd "$(dirname "$0")/../.."
mkdir -p build/stream
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
for split in 0 1; do
    dir=build/stream/m$split
    verilator --binary --timing -j 4 --top-module stream_tb -Wno-fatal -GSPLIT=$split \
        --Mdir "$tmp/m$split" rtl/*.sv rtl/{cpu,gpu}/*.v rtl/gpu/*.sv research/stream/stream_tb.sv >"$dir.log" 2>&1 || { tail -30 "$dir.log"; exit 1; }
    mkdir -p "$dir"
    cp "$tmp/m$split/Vstream_tb" "$dir/"
done
