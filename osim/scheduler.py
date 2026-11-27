"""CPU scheduling: FCFS, SJF, SRTF, Round Robin, Priority (np) and Priority (preemptive).

One tick-based engine drives every policy, so all of them share the same
bookkeeping and return the same result dictionary.
"""
from .validators import validate_processes, validate_quantum

ALGORITHMS = ["FCFS", "SJF", "SRTF", "RR", "PRIORITY", "PRIORITY_P"]
PREEMPTIVE = {"SRTF", "PRIORITY_P"}


def _pick(algo, ready, rem, procs):
    """Choose the next pid from the ready list for a non-RR policy."""
    if algo == "FCFS":
        key = lambda p: (procs[p]["arrival"], p)
    elif algo in ("SJF", "SRTF"):
        key = lambda p: (rem[p] if algo == "SRTF" else procs[p]["burst"], procs[p]["arrival"], p)
    else:  # PRIORITY / PRIORITY_P: lower number = higher priority
        key = lambda p: (procs[p]["priority"], procs[p]["arrival"], p)
    return min(ready, key=key)


def simulate(processes, algo, quantum=4):
    """Run one algorithm. Returns a dict with gantt, per-process rows and averages."""
    algo = algo.upper()
    if algo not in ALGORITHMS:
        raise ValueError(f"unknown algorithm {algo}; choose from {ALGORITHMS}")
    procs = {p["pid"]: p for p in validate_processes(processes)}
    if algo == "RR":
        quantum = validate_quantum(quantum)

    rem = {pid: p["burst"] for pid, p in procs.items()}
    first_start, finish = {}, {}
    arrived, ready = set(), []
    gantt = []                      # list of [pid or 'IDLE', start, end]
    time, running, used = 0, None, 0

    def admit(t):
        for pid in sorted(procs, key=lambda x: (procs[x]["arrival"], x)):
            if pid not in arrived and procs[pid]["arrival"] <= t:
                arrived.add(pid)
                ready.append(pid)

    admit(0)
    while len(finish) < len(procs):
        if running is None:
            if not ready:                       # CPU idle until next arrival
                nxt = min(procs[p]["arrival"] for p in procs if p not in arrived)
                gantt.append(["IDLE", time, nxt])
                time = nxt
                admit(time)
                continue
            if algo == "RR":
                running = ready.pop(0)
            else:
                running = _pick(algo, ready, rem, procs)
                ready.remove(running)
            used = 0
            first_start.setdefault(running, time)
        # execute exactly one time unit
        if gantt and gantt[-1][0] == running and gantt[-1][2] == time:
            gantt[-1][2] += 1
        else:
            gantt.append([running, time, time + 1])
        rem[running] -= 1
        used += 1
        time += 1
        admit(time)
        if rem[running] == 0:
            finish[running] = time
            running = None
        elif algo == "RR" and used == quantum:
            ready.append(running)
            running = None
        elif algo in PREEMPTIVE:
            ready.append(running)       # re-compete every tick
            running = None

    rows = []
    for pid, p in procs.items():
        tat = finish[pid] - p["arrival"]
        rows.append({
            "pid": pid, "arrival": p["arrival"], "burst": p["burst"],
            "priority": p["priority"], "start": first_start[pid],
            "completion": finish[pid], "turnaround": tat,
            "waiting": tat - p["burst"], "response": first_start[pid] - p["arrival"],
        })
    n = len(rows)
    busy = sum(e - s for pid, s, e in gantt if pid != "IDLE")
    order = [g[0] for g in gantt if g[0] != "IDLE"]
    switches = sum(1 for a, b in zip(order, order[1:]) if a != b)
    return {
        "algorithm": algo, "quantum": quantum if algo == "RR" else None,
        "gantt": [tuple(g) for g in gantt], "rows": rows,
        "avg_waiting": round(sum(r["waiting"] for r in rows) / n, 2),
        "avg_turnaround": round(sum(r["turnaround"] for r in rows) / n, 2),
        "avg_response": round(sum(r["response"] for r in rows) / n, 2),
        "context_switches": switches,
        "makespan": time,
        "cpu_utilisation": round(100.0 * busy / time, 1) if time else 0.0,
        "throughput": round(n / time, 3) if time else 0.0,
    }


def compare(processes, quantum=4):
    return {a: simulate(processes, a, quantum) for a in ALGORITHMS}


def page_reference_stream(result, processes):
    """Integration hook: turn a schedule into the page-reference string the
    memory manager sees. Each executed time unit makes its process touch its
    next page (cycling through that process's page list)."""
    pages = {p["pid"]: p.get("pages") for p in processes}
    cursor = {pid: 0 for pid in pages}
    stream = []
    for pid, start, end in result["gantt"]:
        if pid == "IDLE" or not pages.get(pid):
            continue
        for _ in range(end - start):
            pg = pages[pid][cursor[pid] % len(pages[pid])]
            cursor[pid] += 1
            # tag with pid so two processes' page 3 are different pages
            stream.append((pid, pg))
    return stream
