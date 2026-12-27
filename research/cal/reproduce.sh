#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
export PYTHONDONTWRITEBYTECODE=1
bash research/cal/build.sh
for task in experiment analyze boundary stress phase step audit economics crosscheck; do
    python3 "research/cal/$task.py"
done
bash research/cal/kd240/preflight.sh mix_cal mix_switch mix_global mat_switch fir_cal fir_long mat_slow mat_triple mat_phase_a mat_phase_b mat_phase_c
