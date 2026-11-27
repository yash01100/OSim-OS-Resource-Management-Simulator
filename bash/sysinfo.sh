#!/usr/bin/env bash
# sysinfo.sh - live host statistics read from /proc and df (used by OSim menu option 9)
set -u
echo "=== Host system snapshot ==="
echo "Hostname      : $(hostname 2>/dev/null || echo unknown)"
echo "Kernel        : $(uname -sr 2>/dev/null || echo unknown)"
if [ -r /proc/loadavg ]; then
  read -r l1 l5 l15 _ < /proc/loadavg
  echo "Load average  : $l1 (1m)  $l5 (5m)  $l15 (15m)"
fi
if [ -r /proc/cpuinfo ]; then
  echo "CPU cores     : $(grep -c '^processor' /proc/cpuinfo)"
fi
if [ -r /proc/meminfo ]; then
  awk '/MemTotal/{t=$2} /MemAvailable/{a=$2} END{
    if (t>0) printf "Memory        : %.0f MB total, %.0f MB available (%.1f%% used)\n", t/1024, a/1024, 100*(t-a)/t }' /proc/meminfo
fi
echo "Disk (/)      : $(df -h / 2>/dev/null | awk 'NR==2{print $3" used of "$2" ("$5")"}')"
echo "Processes     : $(ls -d /proc/[0-9]* 2>/dev/null | wc -l) running"
