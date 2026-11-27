# OSim - Integrated OS Resource-Management Simulator

**Course:** Operating Systems (final practical capstone)
**Author:** Yash Raj - B.Tech CSE, K.R. Mangalam University (Roll no. 2401010008, Section D)

OSim is **one integrated Python application** that simulates how an operating system shares
its four scarce resources - **CPU time, memory, deadlock-prone resources and disk bandwidth** -
and reports how well each policy does. Everything runs from a single menu and a single JSON
scenario; Bash scripts supply live host statistics and log summaries.

It is *not* a set of separate programs. All modules share one validation layer, one logger,
one reporting layer and one data file - and the **integrated pipeline** (menu option 8) feeds
the output of one module into the next:

```
CPU schedule (Round Robin)  ->  page-reference stream  ->  page replacement (FIFO/LRU/OPT/CLOCK)
        |                                                   
        +-> completion order  ->  I/O request queue  ->  disk scheduling (6 algorithms)
Banker's safety check on the shared resources runs between memory and storage.
```

## Requirements

* Python 3.9+ and Bash (Linux / macOS / WSL)
* `matplotlib` for charts: `pip install matplotlib`
* `Pillow` only for regenerating screenshots: `pip install pillow`

## How to run

```bash
bash run_all.sh                       # everything: tests, demo, charts, screenshots, Bash helpers

python3 main.py                       # interactive menu (loads data/sample_input.json)
python3 main.py --dataset my.json     # interactive menu with your own dataset
python3 main.py --auto                # non-interactive: all modules, writes outputs/
python3 -m unittest discover -s tests -v    # 91 automated tests
```

Exit codes for `--auto`: `0` success, `2` invalid / missing / corrupt dataset.

## Menu

| # | Option | What it does |
|---|--------|--------------|
| 1 | Load dataset | Load and validate a JSON scenario |
| 2 | Enter processes manually | Validated manual entry (re-prompts on bad values) |
| 3 | CPU scheduling | FCFS, SJF, SRTF, Round Robin, Priority, Priority (preemptive); run one or compare all |
| 4 | Page replacement | FIFO, LRU, OPT, CLOCK with step-by-step trace |
| 5 | Contiguous allocation | First / best / worst fit with internal fragmentation |
| 6 | Deadlock | Banker's safety, resource-request, deadlock detection |
| 7 | Disk scheduling | FCFS, SSTF, SCAN, C-SCAN, LOOK, C-LOOK |
| 8 | Integrated pipeline | One scenario flows through all four managers |
| 9 | Analysis & charts | Common datasets, comparison tables, labelled PNG charts, CSV |
| 10 | Bash: system info | `bash/sysinfo.sh` reads /proc and `df` |
| 11 | Bash: log summary | `bash/log_summary.sh` summarises `logs/activity.log` with grep/awk |

## Project layout

```
main.py                 menu, --auto mode, integrated pipeline
osim/scheduler.py       six CPU policies on one tick-based engine
osim/memory.py          page replacement + contiguous allocation
osim/deadlock.py        Banker's safety / request / detection
osim/disk.py            six disk-scheduling algorithms
osim/validators.py      ONE central validation layer (ValidationError)
osim/reporting.py       tables, Gantt, CSV, charts, trace files
osim/analysis.py        Phase 3 datasets and comparisons
osim/bash_bridge.py     Python -> Bash (subprocess, timeout, BashError)
osim/logger.py          activity log -> logs/activity.log
bash/                   sysinfo.sh, log_summary.sh
run_all.sh              reproduces every deliverable
data/sample_input.json  sample input (5 processes, memory, Banker's, disk)
tests/test_osim.py      91 tests (valid / invalid / boundary / integration)
outputs/traces/         output traces for every module + test_results.txt
outputs/tables/         CSV comparison tables
outputs/charts/         PNG charts
outputs/screenshots/    12 terminal screenshots
docs/OSim_Report.docx   concise project report
```

## Sample input format (`data/sample_input.json`)

```json
{
  "quantum": 3, "frames": 5,
  "processes": [{"pid": "P1", "arrival": 0, "burst": 8, "priority": 3,
                 "pages": [1, 2, 1, 3, 1], "io": [98, 183]}],
  "memory":  {"partitions": [100, 500, 200], "process_sizes": [212, 417]},
  "banker":  {"available": [3,2,2], "max": [[4,3,2]], "allocation": [[1,1,0]]},
  "disk":    {"head": 50, "cylinders": 200, "requests": [176, 79, 34]}
}
```

`pages` is the working set each process cycles through while it runs; `io` lists the cylinders
it reads when it finishes. Lower priority number = higher priority.

## Error handling and logging

* Every input passes through `osim/validators.py`; bad values raise `ValidationError`.
* Menu prompts re-prompt on bad input; a last-resort guard keeps the menu alive on any error.
* EOF on stdin exits cleanly; a corrupt dataset exits with code 2.
* Every action, warning and error is appended to `logs/activity.log`.

## Assumptions

Integer time units; zero context-switch cost; lower priority number = higher priority; fixed
memory partitions; C-SCAN / C-LOOK count the return jump; results are simulations, not
measurements of a live kernel.
