"""Deadlock handling: Banker's safety algorithm, resource-request algorithm
and deadlock detection."""
from .validators import validate_banker, validate_request, ValidationError


def _need(maximum, allocation):
    return [[m - a for m, a in zip(mr, ar)] for mr, ar in zip(maximum, allocation)]


def safety(available, maximum, allocation):
    """Banker's safety algorithm. Returns safe flag, safe sequence and a step log."""
    available, maximum, allocation = validate_banker(available, maximum, allocation)
    n, m = len(maximum), len(available)
    need = _need(maximum, allocation)
    work = list(available)
    finished = [False] * n
    seq, steps = [], []
    progress = True
    while progress and len(seq) < n:
        progress = False
        for i in range(n):
            if not finished[i] and all(need[i][j] <= work[j] for j in range(m)):
                before = list(work)
                work = [work[j] + allocation[i][j] for j in range(m)]
                finished[i] = True
                seq.append(f"P{i}")
                steps.append({"process": f"P{i}", "need": need[i],
                              "work_before": before, "work_after": list(work)})
                progress = True
    safe = len(seq) == n
    return {"safe": safe, "sequence": seq if safe else seq,
            "stuck": [f"P{i}" for i in range(n) if not finished[i]],
            "need": need, "steps": steps}


def request(pid, req, available, maximum, allocation):
    """Resource-request algorithm: grant only if the resulting state is safe."""
    available, maximum, allocation = validate_banker(available, maximum, allocation)
    n, m = len(maximum), len(available)
    if not isinstance(pid, int) or not 0 <= pid < n:
        raise ValidationError(f"process index must be 0..{n - 1}, got {pid!r}")
    req = validate_request(req, m)
    need = _need(maximum, allocation)
    if any(req[j] > need[pid][j] for j in range(m)):
        return {"granted": False, "reason": "request exceeds the process's maximum claim"}
    if any(req[j] > available[j] for j in range(m)):
        return {"granted": False, "reason": "resources not available - process must wait"}
    new_avail = [available[j] - req[j] for j in range(m)]
    new_alloc = [list(r) for r in allocation]
    for j in range(m):
        new_alloc[pid][j] += req[j]
    check = safety(new_avail, maximum, new_alloc)
    if check["safe"]:
        return {"granted": True, "reason": "state stays safe",
                "sequence": check["sequence"], "available": new_avail}
    return {"granted": False, "reason": "granting would leave the system in an UNSAFE state"}


def detect(available, allocation, requests):
    """Deadlock detection (like Banker's but with *current* requests)."""
    n, m = len(allocation), len(available)
    if len(requests) != n:
        raise ValidationError("allocation and request matrices differ in length")
    work = list(available)
    finish = [all(a == 0 for a in allocation[i]) for i in range(n)]
    changed = True
    while changed:
        changed = False
        for i in range(n):
            if not finish[i] and all(requests[i][j] <= work[j] for j in range(m)):
                work = [work[j] + allocation[i][j] for j in range(m)]
                finish[i] = True
                changed = True
    dead = [f"P{i}" for i in range(n) if not finish[i]]
    return {"deadlocked": bool(dead), "processes": dead}
