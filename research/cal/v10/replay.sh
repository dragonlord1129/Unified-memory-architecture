#!/usr/bin/env bash
# Read-only replay of reported decisions and experimental checks. No FPGA needed.
set -euo pipefail
cd "$(dirname "$0")/../../.."
for file in v5/physical v5/wall v6/audit v9/verify v9/board_audit v10/pairs v10/wall v10/diagnostic v10/pico/score v10/dense v10/intervals v10/check_claims v10/equal_budget; do
    python3 -B research/cal/"$file".py
done
bash research/cal/v8/replay.sh
