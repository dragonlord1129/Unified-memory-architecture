#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../../../.."
out="$PWD/build/v10/pico"
src="$PWD/research/cal/v10/pico"
mkdir -p "$out"
revision=ef203c2b0a3fb793280f5114941416c425c5b461
if [ ! -s "$out/picorv32.v" ]; then
  curl -fsSL "https://raw.githubusercontent.com/YosysHQ/picorv32/$revision/picorv32.v" -o "$out/picorv32.v"
fi
echo "0836050971b3c6cdd28ac3b1e5719a67fb645161912bef1e472e63995ceb0622  $out/picorv32.v" | sha256sum -c -
scratch=$(mktemp -d /tmp/cal-pico.XXXXXXXX)
trap 'rm -rf "$scratch"' EXIT
cp "$out/picorv32.v" "$scratch/"
(cd "$scratch"
cp "$src/stream_top.sv" "$src/tb.cpp" .
verilator --cc --exe --build -j 3 -Wno-PINMISSING --top-module stream_top --Mdir model \
    stream_top.sv picorv32.v tb.cpp)
"$scratch/model/Vstream_top" > "$out/stream.csv"
cmp "$out/stream.csv" results/cal/v10/pico/stream.csv
python3 -B "$src/score.py"
