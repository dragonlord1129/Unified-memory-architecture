#!/usr/bin/env bash
set -eu
cd "$(dirname "$0")/../../.."
out="$PWD/build/cal/axi"
mkdir -p "$out"
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
export out tmp
check_cal() {
 local tag=$1 split=$2 dir="$tmp/$1-$2"
 local extra=()
 if [[ "$tag" == *_off ]]; then extra+=(--no-interval); fi
 mkdir "$dir" && python3 research/cal/kd240/pack.py "${tag%_off}" "$dir" "${extra[@]}" || return 1
 (
 cd "$dir" || exit 1
 verilator --binary --timing -j 2 -Wno-fatal --top-module axi_tb -GSPLIT="$split" \
   -DFIR_DUAL -DUMA_AXI_MONITOR -DK24_DMA_REQUEST_DATA -DCAL_MONITOR \
   src/rtl/*.sv src/rtl/{cpu,gpu}/*.v src/rtl/gpu/*.sv src/{uma_axi,axi_tb}.sv >"$out/$tag-$split.log" 2>&1 &&
   obj_dir/Vaxi_tb >>"$out/$tag-$split.log" 2>&1 &&
   test "$(grep -c CAL_AXI_PASS "$out/$tag-$split.log")" = 2
 ) || { tail -10 "$out/$tag-$split.log"; return 1; }
 echo "$tag $split PASS"
}
export -f check_cal
for tag in "$@"; do for split in 0 1; do echo "$tag $split"; done; done | xargs -P"${AXI_JOBS:-4}" -n2 bash -c 'check_cal "$@"' _
