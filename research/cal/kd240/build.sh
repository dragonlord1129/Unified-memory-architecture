#!/usr/bin/env bash
set -eu
cd "$(dirname "$0")/../../.."
tag=${1:?Supply a case name from pack.py}
stage=$(mktemp -d)
echo "Vivado work directory: $stage"
shift
suffix=""
if [[ ${1:-} == --no-interval ]]; then suffix="_off"; fi
python3 research/cal/kd240/pack.py "$tag" "$stage" "$@"
dest="${CAL_BUILD_ROOT:-$PWD/build/cal/kd240}/$tag$suffix"
mkdir -p "$dest"
cd "$stage"
export UMA_MODE=dual
"${VIVADO:-vivado}" -mode batch -source src/kd240.tcl >console.log 2>&1 || { tail -30 console.log; exit 1; }
cp uma.bit uma.hwh expected.json verify.py route.rpt timing.rpt utilization.rpt drc.rpt "$dest/"
# Retain the precise inputs for release checks even after temporary files expire.
mkdir -p "$dest/inputs"
cp -r src cpu.hex dma_cpu.hex gpu.hex console.log expected.json "$dest/inputs/"
echo "$dest"
