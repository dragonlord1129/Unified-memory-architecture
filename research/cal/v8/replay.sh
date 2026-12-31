#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../../.."
for name in address_check period terminal processor stalls target check_reports audit; do
    python3 -B "research/cal/v8/$name.py"
done
