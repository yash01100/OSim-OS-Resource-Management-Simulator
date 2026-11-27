#!/usr/bin/env bash
# log_summary.sh <logfile> - summarise the OSim activity log with grep/awk
f="${1:-logs/activity.log}"
if [ ! -f "$f" ]; then echo "log file not found: $f" >&2; exit 1; fi
echo "=== Activity log summary: $f ==="
echo "Total entries : $(wc -l < "$f")"
awk -F'|' '{gsub(/ /,"",$2); c[$2]++} END{for (k in c) printf "  %-8s %d\n", k, c[k]}' "$f" | sort
echo "Most recent errors:"
grep -E '\| ERROR' "$f" | tail -3 | sed 's/^/  /' || true
echo "Actions by type (first two words of each message):"
awk -F' [|] ' 'NF>=3 {split($3, w, " "); print w[1] " " w[2]}' "$f" | sort | uniq -c | sort -rn | head -6 | sed 's/^/  /'
