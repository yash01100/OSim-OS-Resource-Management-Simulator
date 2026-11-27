"""Disk scheduling: FCFS, SSTF, SCAN, C-SCAN, LOOK, C-LOOK.

Convention: C-SCAN / C-LOOK count the long return jump as head movement.
SCAN / C-SCAN / LOOK / C-LOOK start by moving toward higher cylinders
unless direction='down' is requested.
"""
from .validators import validate_disk

DISK_ALGOS = ["FCFS", "SSTF", "SCAN", "C-SCAN", "LOOK", "C-LOOK"]


def schedule(requests, head, cylinders, algo, direction="up"):
    algo = algo.upper()
    if algo not in DISK_ALGOS:
        raise ValueError(f"unknown algorithm {algo}; choose from {DISK_ALGOS}")
    if direction not in ("up", "down"):
        raise ValueError("direction must be 'up' or 'down'")
    requests, head, cylinders = validate_disk(requests, head, cylinders)
    last = cylinders - 1
    pending = list(requests)
    path = [head]

    if algo == "FCFS":
        path += pending
    elif algo == "SSTF":
        cur = head
        while pending:
            nxt = min(pending, key=lambda r: (abs(r - cur), r))
            pending.remove(nxt)
            path.append(nxt)
            cur = nxt
    else:
        lower = sorted(r for r in pending if r < head)
        upper = sorted(r for r in pending if r >= head)
        up_first = direction == "up"
        edge = algo in ("SCAN", "C-SCAN")
        if algo in ("SCAN", "LOOK"):
            if up_first:
                path += upper
                if edge and lower:
                    path.append(last)
                path += reversed(lower)
            else:
                path += reversed(lower)
                if edge and upper:
                    path.append(0)
                path += upper
        else:  # circular variants
            if up_first:
                path += upper
                if lower:
                    if edge:
                        path += [last, 0]
                    path += lower
            else:
                path += reversed(lower)
                if upper:
                    if edge:
                        path += [0, last]
                    path += reversed(upper)

    movement = sum(abs(a - b) for a, b in zip(path, path[1:]))
    # service order: walk the path and consume real requests only, so the
    # synthetic edge / return-jump stops (0, last) are not reported as served
    remaining = list(requests)
    served = []
    for stop in path[1:]:
        if stop in remaining:
            remaining.remove(stop)
            served.append(stop)
    return {"algorithm": algo, "head": head, "cylinders": cylinders,
            "path": path, "service_order": served,
            "total_movement": movement,
            "avg_seek": round(movement / len(requests), 2)}


def compare(requests, head, cylinders, direction="up"):
    return {a: schedule(requests, head, cylinders, a, direction) for a in DISK_ALGOS}
