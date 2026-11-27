#!/usr/bin/env bash
# run_all.sh - reproduce everything: tests, automatic demo, charts, screenshots
set -e
cd "$(dirname "$0")"
echo "[1/4] Running unit tests..."
python3 -m unittest discover -s tests -v 2>&1 | tee outputs/traces/test_results.txt | tail -5
echo "[2/4] Running automatic demo (all modules, dataset: data/sample_input.json)..."
python3 main.py --auto data/sample_input.json
echo "[3/4] Generating screenshots..."
python3 tools/make_screenshots.py
echo "[4/4] Bash helpers..."
bash bash/sysinfo.sh
bash bash/log_summary.sh logs/activity.log
echo "Done. See outputs/ for traces, tables, charts and screenshots."
