#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/../../.."
mkdir -p build/v9
bash research/cal/build.sh
python3 -B research/cal/v5/priority.py . build/v9/priority.csv
PYTHONPATH=research/cal:research/cal/v5 python3 -B - <<'PY'
from priority import cases
import run
run.sweep(cases(),run.ROOT/'build/v9/alternate_policy.csv')
PY
python3 -B research/cal/v9/verify.py --fresh
