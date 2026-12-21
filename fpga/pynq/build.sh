#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
root=$PWD
mode=${1:-uma}
case "$mode" in uma|serial|overlap|dual|optical) ;; *) echo "Expected uma, serial, overlap, dual or optical"; exit 2;; esac
reuse=${2:-1}
case "$mode:$reuse" in *:1) tag=$mode ;; uma:26|uma:27|overlap:26|overlap:27) tag=$mode-$reuse ;; *) echo "Unsupported reuse"; exit 2;; esac
export UMA_MODE="$mode"
out=$root/build/pynq/kd240
mkdir -p "$out"
stage=$(mktemp -d /tmp/$tag-kd240.XXXXXX)
dest="$out/${stage##*/}"
mkdir "$dest"
echo "$dest" > "$out/latest-$tag-progress"
echo "$stage" > "$out/latest-run"
echo "Build directory: $stage"
cd "$stage"
mkdir src
cp -r "$root/rtl" src/
cp "$root"/fpga/pynq/{uma_axi.sv,kd240.tcl} src/
if [[ $mode == optical ]]; then
    python3 "$root/fpga/pynq/dual_rom.py" . --optical
elif [[ $mode == dual ]]; then
    python3 "$root/fpga/pynq/dual_rom.py" .
else
    cp "$root"/build/stream/demo/"$mode-$reuse"/{cpu,gpu,gold}.hex .
fi
cp "$root/fpga/pynq/benchmark.py" .
vivado=${VIVADO:-vivado}
echo "epoch available_MiB swap_free_MiB" > memory.log
sample() {
    awk -v ts="$(date +%s)" '/MemAvailable:/{a=int($2/1024)} /SwapFree:/{s=int($2/1024)} END{print ts,a,s}' /proc/meminfo >> memory.log
}
sample
"$vivado" -mode batch -source src/kd240.tcl > console.log 2>&1 &
pid=$!
while kill -0 "$pid" 2>/dev/null; do
    sample
    cp memory.log console.log "$dest/"
    for file in synth.dcp routed.dcp; do
        if [[ -s $file && ! -e $dest/$file ]] && grep -Fq "/$file' has been generated." console.log; then
            cp "$file" "$dest/"
        fi
    done
    sleep 5
done
sample
wait "$pid" || { tail -30 console.log; exit 1; }
test -s uma.bit && test -s uma.hwh || exit 1
python3 "$root/fpga/pynq/verify_overlay.py" "$stage"
cp -a "$stage/." "$dest/"
echo "$dest" > "$out/latest-$tag"
if [[ $tag == uma ]]; then echo "$dest" > "$out/latest-success"; fi
echo "Saved: $dest"
tail -12 console.log
