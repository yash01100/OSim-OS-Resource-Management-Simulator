"""Memory management: page replacement (FIFO, LRU, OPT, CLOCK) and
contiguous partition allocation (first / best / worst fit)."""
from .validators import validate_frames, validate_partitions

PAGING = ["FIFO", "LRU", "OPT", "CLOCK"]
FITS = ["first", "best", "worst"]


def page_replace(refs, frames, algo):
    """Simulate demand paging. `refs` may hold any hashable page ids, so the
    integrated pipeline can pass (pid, page) tuples."""
    algo = algo.upper()
    if algo not in PAGING:
        raise ValueError(f"unknown algorithm {algo}; choose from {PAGING}")
    frames = validate_frames(frames)
    refs = list(refs)
    if not refs:
        raise ValueError("reference string is empty")

    mem = []                       # resident pages (order matters for FIFO/CLOCK)
    last_used = {}                 # LRU bookkeeping
    ref_bit, hand = {}, 0          # CLOCK bookkeeping
    trace, faults = [], 0

    for i, page in enumerate(refs):
        fault, victim = False, None
        if page in mem:
            last_used[page] = i
            if algo == "CLOCK":
                ref_bit[page] = 1
        else:
            fault = True
            faults += 1
            if len(mem) < frames:
                mem.append(page)
                if algo == "CLOCK":
                    ref_bit[page] = 1
            else:
                if algo == "FIFO":
                    victim = mem.pop(0)
                    mem.append(page)
                elif algo == "LRU":
                    victim = min(mem, key=lambda p: last_used[p])
                    mem[mem.index(victim)] = page
                elif algo == "OPT":
                    future = refs[i + 1:]
                    def next_use(p):
                        return future.index(p) if p in future else len(future) + 1
                    victim = max(mem, key=next_use)
                    mem[mem.index(victim)] = page
                else:  # CLOCK (second chance)
                    while True:
                        cand = mem[hand]
                        if ref_bit[cand]:
                            ref_bit[cand] = 0
                            hand = (hand + 1) % frames
                        else:
                            victim = cand
                            mem[hand] = page
                            ref_bit.pop(cand)
                            ref_bit[page] = 1
                            hand = (hand + 1) % frames
                            break
            last_used[page] = i
        trace.append({"step": i + 1, "ref": page, "frames": list(mem),
                      "fault": fault, "victim": victim})
    n = len(refs)
    return {"algorithm": algo, "frames": frames, "refs": refs, "faults": faults,
            "hits": n - faults, "hit_ratio": round(100.0 * (n - faults) / n, 1),
            "fault_rate": round(100.0 * faults / n, 1), "trace": trace}


def compare_paging(refs, frame_counts):
    return {f: {a: page_replace(refs, f, a)["faults"] for a in PAGING}
            for f in frame_counts}


def allocate(partitions, sizes, strategy):
    """Fixed-partition allocation. Returns placement per process plus
    internal fragmentation and utilisation."""
    strategy = strategy.lower()
    if strategy not in FITS:
        raise ValueError(f"unknown strategy {strategy}; choose from {FITS}")
    partitions, sizes = validate_partitions(partitions, sizes)
    free = list(partitions)
    taken = [None] * len(partitions)
    placement, internal = [], 0
    for idx, size in enumerate(sizes):
        cands = [j for j, f in enumerate(free) if taken[j] is None and f >= size]
        if not cands:
            placement.append({"process": f"P{idx + 1}", "size": size,
                              "partition": None, "waste": None})
            continue
        if strategy == "first":
            j = cands[0]
        elif strategy == "best":
            j = min(cands, key=lambda k: (free[k], k))
        else:
            j = max(cands, key=lambda k: (free[k], -k))
        taken[j] = idx
        waste = free[j] - size
        internal += waste
        placement.append({"process": f"P{idx + 1}", "size": size,
                          "partition": j + 1, "waste": waste})
    placed = [p for p in placement if p["partition"] is not None]
    used = sum(p["size"] for p in placed)
    return {"strategy": strategy, "placement": placement,
            "internal_fragmentation": internal,
            "unplaced": [p["process"] for p in placement if p["partition"] is None],
            "utilisation": round(100.0 * used / sum(partitions), 1)}
