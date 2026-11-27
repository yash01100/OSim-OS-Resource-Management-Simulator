#!/usr/bin/env python3
"""OSim - Integrated OS Resource-Management Simulator (menu-driven).

Usage:
    python3 main.py                      interactive menu (loads data/sample_input.json)
    python3 main.py --auto [dataset]     run every module non-interactively, write traces
    python3 main.py --dataset file.json  interactive menu with a different dataset
"""
import json
import os
import sys

from osim import analysis, bash_bridge, deadlock, disk, memory, scheduler
from osim import reporting as rep
from osim.logger import BASE, log
from osim.validators import ValidationError, read_int, validate_processes, validate_scenario

DEFAULT_DATA = os.path.join(BASE, "data", "sample_input.json")


# ------------------------------------------------------------ dataset I/O
def load_scenario(path):
    try:
        with open(path, encoding="utf-8") as fh:
            raw = json.load(fh)
    except FileNotFoundError:
        raise ValidationError(f"dataset file not found: {path}")
    except json.JSONDecodeError as exc:
        raise ValidationError(f"dataset is not valid JSON ({exc.msg} at line {exc.lineno})")
    except OSError as exc:
        raise ValidationError(f"cannot read dataset: {exc}")
    sc = validate_scenario(raw)
    for key in ("deadlock_detection", "banker_requests"):
        if key in raw:
            sc[key] = raw[key]
    sc["_path"] = path
    log(f"dataset loaded: {os.path.relpath(path, BASE) if path.startswith(BASE) else path}")
    return sc


# ------------------------------------------------------------ module runners
def run_cpu(sc, algo=None, quantum=None):
    q = quantum or sc["quantum"]
    res = scheduler.simulate(sc["processes"], algo, q)
    text = rep.schedule_report(res)
    log(f"CPU scheduling run: {res['algorithm']} avg_wait={res['avg_waiting']}")
    return res, text


def cpu_compare_text(sc, quantum=None):
    res = scheduler.compare(sc["processes"], quantum or sc["quantum"])
    rows = [[a, r["avg_waiting"], r["avg_turnaround"], r["avg_response"],
             r["context_switches"], f"{r['cpu_utilisation']}%"] for a, r in res.items()]
    log("CPU comparison run on loaded dataset")
    return rep.table(["Algorithm", "Avg wait", "Avg TAT", "Avg resp", "Ctx sw", "CPU util"], rows,
                     f"CPU scheduling comparison (RR quantum={quantum or sc['quantum']})")


def run_paging(refs, frames, algo):
    res = memory.page_replace(refs, frames, algo)
    log(f"paging run: {res['algorithm']} frames={frames} faults={res['faults']}")
    return res, rep.paging_report(res)


def run_deadlock_demo(sc):
    b = sc["banker"]
    out = [rep.safety_report(deadlock.safety(b["available"], b["max"], b["allocation"]))]
    for q in sc.get("banker_requests", []):
        try:
            r = deadlock.request(q["pid"], q["request"], b["available"], b["max"], b["allocation"])
            verdict = "GRANTED" if r["granted"] else "DENIED"
            out.append(f"Request P{q['pid']} {q['request']}: {verdict} - {r['reason']}")
            log(f"banker request P{q['pid']} {q['request']} -> {verdict}")
        except ValidationError as exc:
            out.append(f"Request P{q.get('pid')} {q.get('request')}: INVALID - {exc}")
            log(f"banker request rejected: {exc}", "WARNING")
    d = sc.get("deadlock_detection")
    if d:
        r = deadlock.detect(d["available"], d["allocation"], d["requests"])
        out.append("Deadlock detection: " + (
            "DEADLOCK among " + ", ".join(r["processes"]) if r["deadlocked"] else "no deadlock"))
        log(f"deadlock detection -> {r}")
    return "\n".join(out)


def run_disk_all(sc):
    d = sc["disk"]
    res = disk.compare(d["requests"], d["head"], d["cylinders"])
    parts = [rep.disk_report(r) for r in res.values()]
    rows = sorted(([a, r["total_movement"], r["avg_seek"]] for a, r in res.items()),
                  key=lambda x: x[1])
    parts.append(rep.table(["Algorithm", "Total movement", "Avg seek"], rows,
                           "Disk comparison (best first)"))
    log("disk comparison run")
    return "\n\n".join(parts)


def run_pipeline(sc):
    """The integration: ONE scenario flows through all four resource managers."""
    out = ["######## INTEGRATED PIPELINE ########",
           f"Scenario: {sc.get('name', 'unnamed')}   processes={len(sc['processes'])}  "
           f"RR quantum={sc['quantum']}  frames={sc['frames']}", ""]
    out.append("STAGE 1 - CPU scheduling (Round Robin decides execution order)")
    res = scheduler.simulate(sc["processes"], "RR", sc["quantum"])
    out += [rep.schedule_report(res), ""]

    out.append("STAGE 2 - Memory: the schedule becomes a page-reference stream")
    stream = scheduler.page_reference_stream(res, sc["processes"])
    refs = [f"{pid}:{pg}" for pid, pg in stream]
    out.append(f"Reference stream ({len(refs)} refs): " + " ".join(refs))
    rows = []
    for algo in memory.PAGING:
        r = memory.page_replace(refs, sc["frames"], algo)
        rows.append([algo, r["faults"], r["hits"], f"{r['hit_ratio']}%"])
    out.append(rep.table(["Algorithm", "Faults", "Hits", "Hit ratio"], rows,
                         f"Page replacement on the scheduled stream ({sc['frames']} frames)"))
    out.append("")

    out.append("STAGE 3 - Deadlock avoidance on the shared resources")
    b = sc["banker"]
    out += [rep.safety_report(deadlock.safety(b["available"], b["max"], b["allocation"])), ""]

    out.append("STAGE 4 - Storage: I/O requests queued in process-completion order")
    done_order = [r["pid"] for r in sorted(res["rows"], key=lambda r: r["completion"])]
    io = {p["pid"]: p.get("io", []) for p in sc["processes"]}
    queue = [c for pid in done_order for c in io[pid]]
    if queue:
        d = sc["disk"]
        out.append(f"Completion order: {' '.join(done_order)}   I/O queue: {queue}")
        dres = disk.compare(queue, d["head"], d["cylinders"])
        rows = sorted(([a, r["total_movement"]] for a, r in dres.items()), key=lambda x: x[1])
        out.append(rep.table(["Algorithm", "Total movement"], rows,
                             f"Disk scheduling (head {d['head']})"))
    else:
        out.append("No I/O requests in this scenario.")
    out += ["", "Pipeline finished: CPU -> memory -> deadlock -> storage -> report."]
    log("integrated pipeline run")
    return "\n".join(out)


# ------------------------------------------------------------ interactive helpers
def ask(prompt):
    return input(prompt).strip()


def choose(title, options):
    print(f"\n{title}")
    for i, o in enumerate(options, 1):
        print(f"  {i}. {o}")
    return options[read_int("Choice: ", 1, len(options), ask) - 1]


def manual_processes():
    n = read_int("How many processes (1-20)? ", 1, 20, ask)
    procs = []
    for i in range(1, n + 1):
        print(f"-- Process P{i}")
        procs.append({"pid": f"P{i}",
                      "arrival": read_int("  arrival time (0-1000): ", 0, 1000, ask),
                      "burst": read_int("  burst time   (1-1000): ", 1, 1000, ask),
                      "priority": read_int("  priority (1=highest, 1-99): ", 1, 99, ask)})
    return validate_processes(procs)


def read_refs():
    while True:
        raw = ask("Page reference string (e.g. 7 0 1 2 0 3): ")
        try:
            from osim.validators import validate_refs
            return validate_refs(raw)
        except ValidationError as exc:
            print(f"  ! {exc}")
            log(f"invalid reference string rejected: {exc}", "WARNING")


def menu_text(sc):
    return f"""
==================== OSim - OS Resource Manager ====================
 Dataset: {os.path.basename(sc.get('_path', 'manual entry'))}  ({len(sc['processes'])} processes)
  1. Load a dataset from JSON file       7. Disk scheduling
  2. Enter processes manually            8. Integrated pipeline (all modules)
  3. CPU scheduling                      9. Analysis & charts (Phase 3)
  4. Page replacement                   10. Bash: live system info
  5. Contiguous memory allocation       11. Bash: activity-log summary
  6. Deadlock (Banker's / detection)     0. Exit
===================================================================="""


def handle(choice, sc):
    if choice == 1:
        path = ask("Path to JSON dataset [Enter = default]: ") or DEFAULT_DATA
        return load_scenario(path), None
    if choice == 2:
        sc = dict(sc)
        sc["processes"] = manual_processes()
        sc["_path"] = "manual entry"
        log(f"manual entry: {len(sc['processes'])} processes")
        return sc, "Processes stored."
    if choice == 3:
        mode = choose("CPU scheduling", ["Run one algorithm"] + ["Compare all algorithms"])
        if mode.startswith("Compare"):
            q = read_int("Round Robin quantum (1-1000): ", 1, 1000, ask)
            return sc, cpu_compare_text(sc, q)
        algo = choose("Algorithm", scheduler.ALGORITHMS)
        q = read_int("Round Robin quantum (1-1000): ", 1, 1000, ask) if algo == "RR" else sc["quantum"]
        return sc, run_cpu(sc, algo, q)[1]
    if choice == 4:
        src = choose("Reference string", ["Type my own", "Use the textbook string", "Use stream from dataset"])
        if src.startswith("Type"):
            refs = read_refs()
        elif src.startswith("Use the"):
            refs = analysis.REF_STRINGS["textbook"]
        else:
            res = scheduler.simulate(sc["processes"], "RR", sc["quantum"])
            refs = [f"{p}:{g}" for p, g in scheduler.page_reference_stream(res, sc["processes"])]
        frames = read_int("Number of frames (1-64): ", 1, 64, ask)
        algo = choose("Algorithm", memory.PAGING)
        return sc, run_paging(refs, frames, algo)[1]
    if choice == 5:
        parts = sc["memory"]["partitions"]
        sizes = sc["memory"]["process_sizes"]
        strat = choose("Strategy", memory.FITS)
        return sc, rep.allocation_report(memory.allocate(parts, sizes, strat))
    if choice == 6:
        return sc, run_deadlock_demo(sc)
    if choice == 7:
        return sc, run_disk_all(sc)
    if choice == 8:
        return sc, run_pipeline(sc)
    if choice == 9:
        return sc, analysis.full_analysis()
    if choice == 10:
        return sc, bash_bridge.system_info()
    if choice == 11:
        return sc, bash_bridge.log_summary()
    raise ValidationError("unknown menu option")


def interactive(path):
    try:
        sc = load_scenario(path)
    except ValidationError as exc:
        print(f"Cannot start: {exc}")
        log(f"startup dataset rejected: {exc}", "ERROR")
        return 2
    log("session started (interactive)")
    while True:
        print(menu_text(sc))
        try:
            choice = read_int("Select an option: ", 0, 11, ask)
            if choice == 0:
                break
            sc, text = handle(choice, sc)
            if text:
                print("\n" + text)
        except (EOFError, KeyboardInterrupt):
            print("\nInput closed - exiting.")
            log("session ended: input closed", "WARNING")
            return 0
        except (ValidationError, ValueError, bash_bridge.BashError) as exc:
            print(f"\n  ERROR: {exc}")
            log(f"user-visible error: {exc}", "ERROR")
        except Exception as exc:                     # last-resort guard: menu stays alive
            print(f"\n  UNEXPECTED ERROR ({type(exc).__name__}): {exc}")
            log(f"unexpected {type(exc).__name__}: {exc}", "ERROR")
    log("session ended normally")
    print("Goodbye.")
    return 0


def auto(path):
    try:
        sc = load_scenario(path)
    except ValidationError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        log(f"auto run aborted: {exc}", "ERROR")
        return 2
    log("session started (auto)")
    for algo in scheduler.ALGORITHMS:
        res, text = run_cpu(sc, algo)
        rep.save_trace(f"cpu_{algo.lower()}.txt", text)
    rep.save_trace("cpu_comparison.txt", cpu_compare_text(sc))
    res = scheduler.simulate(sc["processes"], "RR", sc["quantum"])
    refs = [f"{p}:{g}" for p, g in scheduler.page_reference_stream(res, sc["processes"])]
    for algo in memory.PAGING:
        rep.save_trace(f"paging_{algo.lower()}.txt", run_paging(refs, sc["frames"], algo)[1])
    alloc = "\n\n".join(rep.allocation_report(memory.allocate(
        sc["memory"]["partitions"], sc["memory"]["process_sizes"], s)) for s in memory.FITS)
    rep.save_trace("allocation.txt", alloc)
    rep.save_trace("deadlock.txt", run_deadlock_demo(sc))
    rep.save_trace("disk.txt", run_disk_all(sc))
    pipe = run_pipeline(sc)
    rep.save_trace("pipeline.txt", pipe)
    print(pipe)
    rep.save_trace("analysis.txt", analysis.full_analysis())
    try:
        rep.save_trace("bash_sysinfo.txt", bash_bridge.system_info())
    except bash_bridge.BashError as exc:
        print(f"(bash helper skipped: {exc})")
    log("session ended normally (auto)")
    print("\nAuto run complete - traces in outputs/traces, tables in outputs/tables, "
          "charts in outputs/charts.")
    return 0


def main(argv):
    if len(argv) > 1 and argv[1] == "--auto":
        return auto(argv[2] if len(argv) > 2 else DEFAULT_DATA)
    if len(argv) > 2 and argv[1] == "--dataset":
        return interactive(argv[2])
    if len(argv) > 1 and argv[1] in ("-h", "--help"):
        print(__doc__)
        return 0
    return interactive(DEFAULT_DATA)


if __name__ == "__main__":
    sys.exit(main(sys.argv))
