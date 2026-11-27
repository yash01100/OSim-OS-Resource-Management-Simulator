"""Phase 3: run common datasets through every algorithm, build comparison
tables (text + CSV) and labelled charts."""
import random

from . import disk, memory, scheduler
from . import reporting as rep
from .logger import log

QUANTUM = 4

CPU_DATASETS = {
    "A: mixed": [
        {"pid": "P1", "arrival": 0, "burst": 7, "priority": 3},
        {"pid": "P2", "arrival": 2, "burst": 4, "priority": 1},
        {"pid": "P3", "arrival": 4, "burst": 1, "priority": 4},
        {"pid": "P4", "arrival": 5, "burst": 4, "priority": 2},
        {"pid": "P5", "arrival": 9, "burst": 6, "priority": 5},
    ],
    "B: convoy": [
        {"pid": "P1", "arrival": 0, "burst": 20, "priority": 3},
        {"pid": "P2", "arrival": 1, "burst": 3, "priority": 1},
        {"pid": "P3", "arrival": 2, "burst": 2, "priority": 2},
        {"pid": "P4", "arrival": 3, "burst": 4, "priority": 4},
        {"pid": "P5", "arrival": 4, "burst": 1, "priority": 5},
    ],
    "C: all at t=0": [
        {"pid": "P1", "arrival": 0, "burst": 6, "priority": 2},
        {"pid": "P2", "arrival": 0, "burst": 8, "priority": 1},
        {"pid": "P3", "arrival": 0, "burst": 7, "priority": 4},
        {"pid": "P4", "arrival": 0, "burst": 3, "priority": 3},
    ],
}

REF_STRINGS = {
    "textbook": [7, 0, 1, 2, 0, 3, 0, 4, 2, 3, 0, 3, 2, 1, 2, 0, 1, 7, 0, 1],
    "locality": [1, 2, 3, 1, 2, 3, 1, 2, 4, 1, 2, 4, 5, 1, 2, 5, 1, 2, 3, 1, 2, 3],
    "belady":   [1, 2, 3, 4, 1, 2, 5, 1, 2, 3, 4, 5],
}

DISK_QUEUES = {
    "textbook": ([98, 183, 37, 122, 14, 124, 65, 67], 53, 200),
    "clustered": ([10, 12, 15, 160, 165, 170, 20, 175], 90, 200),
    "scattered": ([176, 79, 34, 60, 92, 11, 41, 114], 50, 200),
}


def random_workload(rng, n=8):
    return [{"pid": f"P{i + 1}", "arrival": rng.randint(0, 15),
             "burst": rng.randint(1, 12), "priority": rng.randint(1, 5)}
            for i in range(n)]


def cpu_datasets():
    sets = dict(CPU_DATASETS)
    return sets


def analyse_cpu(quantum=QUANTUM):
    algos = scheduler.ALGORITHMS
    metrics = ("avg_waiting", "avg_turnaround", "avg_response", "context_switches")
    table = {m: {} for m in metrics}
    for name, procs in CPU_DATASETS.items():
        res = scheduler.compare(procs, quantum)
        for m in metrics:
            table[m][name] = [res[a][m] for a in algos]
    # dataset D: mean of 30 seeded random workloads
    rng = random.Random(2026)
    acc = {m: [0.0] * len(algos) for m in metrics}
    for _ in range(30):
        res = scheduler.compare(random_workload(rng), quantum)
        for m in metrics:
            for i, a in enumerate(algos):
                acc[m][i] += res[a][m] / 30
    for m in metrics:
        table[m]["D: 30 random (mean)"] = [round(v, 2) for v in acc[m]]

    lines, names = [], list(table["avg_waiting"].keys())
    titles = {"avg_waiting": "Average waiting time", "avg_turnaround": "Average turnaround time",
              "avg_response": "Average response time", "context_switches": "Context switches"}
    for m in metrics:
        rows = [[n] + table[m][n] for n in names]
        lines.append(rep.table(["Dataset"] + algos, rows, f"{titles[m]} (RR quantum={quantum})"))
        rep.save_csv(f"cpu_{m}.csv", ["dataset"] + algos, rows)
        if m != "context_switches":
            rep.bar_chart(f"cpu_{m}.png", f"{titles[m]} by algorithm", names,
                          {a: [table[m][n][i] for n in names] for i, a in enumerate(algos)},
                          "time units", "dataset")
    log("CPU analysis complete (4 datasets x 6 algorithms)")
    return {"table": table, "text": "\n\n".join(lines)}


def analyse_paging():
    out, lines = {}, []
    for name, refs in REF_STRINGS.items():
        frames = [1, 2, 3, 4, 5, 6]
        data = memory.compare_paging(refs, frames)
        out[name] = data
        rows = [[f] + [data[f][a] for a in memory.PAGING] for f in frames]
        lines.append(rep.table(["Frames"] + memory.PAGING, rows,
                               f"Page faults - '{name}' string ({len(refs)} references)"))
        rep.save_csv(f"paging_{name}.csv", ["frames"] + memory.PAGING, rows)
        rep.line_chart(f"page_faults_{name}.png", f"Page faults vs frames ({name} string)",
                       frames, {a: [data[f][a] for f in frames] for a in memory.PAGING},
                       "page faults", "number of frames")
    log("paging analysis complete (3 strings x 4 algorithms x 6 frame counts)")
    return {"data": out, "text": "\n\n".join(lines)}


def analyse_disk():
    out, lines = {}, []
    for name, (reqs, head, cyl) in DISK_QUEUES.items():
        res = disk.compare(reqs, head, cyl)
        out[name] = {a: res[a]["total_movement"] for a in disk.DISK_ALGOS}
    names = list(DISK_QUEUES)
    rows = [[n] + [out[n][a] for a in disk.DISK_ALGOS] for n in names]
    lines.append(rep.table(["Queue"] + disk.DISK_ALGOS, rows, "Total head movement (cylinders)"))
    rep.save_csv("disk_movement.csv", ["queue"] + disk.DISK_ALGOS, rows)
    rep.bar_chart("disk_head_movement.png", "Total head movement by algorithm", names,
                  {a: [out[n][a] for n in names] for a in disk.DISK_ALGOS},
                  "cylinders moved", "request queue")
    reqs, head, cyl = DISK_QUEUES["textbook"]
    for a in ("FCFS", "SSTF", "SCAN"):
        r = disk.schedule(reqs, head, cyl, a)
        rep.head_path_chart(f"head_path_{a.lower()}.png",
                            f"Head path - {a} ({r['total_movement']} cylinders)", r["path"], cyl)
    log("disk analysis complete (3 queues x 6 algorithms)")
    return {"data": out, "text": "\n\n".join(lines)}


def analyse_allocation():
    sets = {"textbook": ([100, 500, 200, 300, 600], [212, 417, 112, 426]),
            "tight": ([120, 250, 180, 400], [115, 240, 175, 390])}
    rows, out = [], {}
    for name, (parts, sizes) in sets.items():
        for strat in memory.FITS:
            r = memory.allocate(parts, sizes, strat)
            out[(name, strat)] = r
            rows.append([name, strat + "-fit", len(sizes) - len(r["unplaced"]),
                         r["internal_fragmentation"], f"{r['utilisation']}%"])
    rep.save_csv("allocation.csv", ["set", "strategy", "placed", "internal_frag", "utilisation"], rows)
    text = rep.table(["Set", "Strategy", "Placed", "Internal frag.", "Utilisation"], rows,
                     "Contiguous allocation comparison")
    log("allocation analysis complete")
    return {"data": out, "text": text}


def full_analysis():
    parts = [analyse_cpu(), analyse_paging(), analyse_disk(), analyse_allocation()]
    return "\n\n".join(p["text"] for p in parts)
