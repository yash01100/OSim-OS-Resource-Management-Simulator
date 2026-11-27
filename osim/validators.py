"""One central validation layer. Every module calls these before running."""


class ValidationError(ValueError):
    """Raised for any invalid user / dataset input."""


def _int(value, name):
    """Return value as int, accepting 4 or 4.0 or '4' but rejecting 4.5, 'x', True."""
    if isinstance(value, bool):
        raise ValidationError(f"{name} must be a whole number, got {value!r}")
    try:
        f = float(value)
        if f != int(f):
            raise ValueError
        return int(f)
    except (TypeError, ValueError, OverflowError):
        raise ValidationError(f"{name} must be a whole number, got {value!r}")


def validate_processes(procs):
    if not isinstance(procs, list) or not procs:
        raise ValidationError("process list is empty")
    if len(procs) > 100:
        raise ValidationError("at most 100 processes are supported")
    seen, clean = set(), []
    for p in procs:
        if not isinstance(p, dict):
            raise ValidationError(f"process entry must be an object, got {p!r}")
        for key in ("pid", "arrival", "burst"):
            if key not in p:
                raise ValidationError(f"process {p.get('pid', '?')} is missing '{key}'")
        pid = str(p["pid"]).strip()
        if not pid:
            raise ValidationError("pid cannot be blank")
        if pid in seen:
            raise ValidationError(f"duplicate pid {pid}")
        seen.add(pid)
        arrival = _int(p["arrival"], f"arrival of {pid}")
        burst = _int(p["burst"], f"burst of {pid}")
        prio = _int(p.get("priority", 0), f"priority of {pid}")
        if arrival < 0:
            raise ValidationError(f"arrival of {pid} cannot be negative ({arrival})")
        if burst <= 0:
            raise ValidationError(f"burst of {pid} must be positive ({burst})")
        item = {"pid": pid, "arrival": arrival, "burst": burst, "priority": prio}
        if "pages" in p:
            item["pages"] = validate_refs(p["pages"], f"pages of {pid}")
        if "io" in p:
            item["io"] = [_int(c, f"io request of {pid}") for c in p["io"]]
        clean.append(item)
    return clean


def validate_quantum(q):
    q = _int(q, "time quantum")
    if q <= 0:
        raise ValidationError(f"time quantum must be positive ({q})")
    if q > 1000:
        raise ValidationError(f"time quantum is unreasonably large ({q})")
    return q


def validate_frames(n):
    n = _int(n, "frame count")
    if n < 1 or n > 64:
        raise ValidationError(f"frame count must be between 1 and 64 ({n})")
    return n


def validate_refs(refs, name="reference string"):
    if isinstance(refs, str):
        refs = refs.replace(",", " ").split()
    if not isinstance(refs, (list, tuple)) or not refs:
        raise ValidationError(f"{name} is empty")
    if len(refs) > 5000:
        raise ValidationError(f"{name} is too long (max 5000)")
    out = []
    for r in refs:
        r = _int(r, f"page number in {name}")
        if r < 0:
            raise ValidationError(f"page numbers cannot be negative ({r})")
        out.append(r)
    return out


def validate_partitions(parts, sizes):
    if not parts or not sizes:
        raise ValidationError("partition list and process-size list must both be non-empty")
    parts = [_int(x, "partition size") for x in parts]
    sizes = [_int(x, "process size") for x in sizes]
    if any(x <= 0 for x in parts + sizes):
        raise ValidationError("partition and process sizes must be positive")
    return parts, sizes


def validate_banker(available, maximum, allocation):
    if not available or not maximum or not allocation:
        raise ValidationError("available, max and allocation are all required")
    m = len(available)
    available = [_int(x, "available") for x in available]
    if any(x < 0 for x in available):
        raise ValidationError("available resources cannot be negative")
    if len(maximum) != len(allocation):
        raise ValidationError(
            f"max has {len(maximum)} rows but allocation has {len(allocation)}")
    mx_out, al_out = [], []
    for i, (mx, al) in enumerate(zip(maximum, allocation)):
        if len(mx) != m or len(al) != m:
            raise ValidationError(f"row P{i} must have {m} resource columns")
        mrow, arow = [], []
        for j in range(m):
            a, b = _int(al[j], "allocation"), _int(mx[j], "max")
            if a < 0 or b < 0:
                raise ValidationError(f"negative value in P{i}")
            if a > b:
                raise ValidationError(
                    f"P{i} allocation ({a}) exceeds its maximum claim ({b}) for R{j}")
            mrow.append(b)
            arow.append(a)
        mx_out.append(mrow)
        al_out.append(arow)
    return available, mx_out, al_out


def validate_request(request, m):
    request = [_int(x, "request") for x in request]
    if len(request) != m:
        raise ValidationError(f"request needs {m} values, got {len(request)}")
    if any(x < 0 for x in request):
        raise ValidationError("request values cannot be negative")
    return request


def validate_disk(requests, head, cylinders):
    cylinders = _int(cylinders, "cylinder count")
    if cylinders < 2 or cylinders > 100000:
        raise ValidationError(f"cylinder count must be 2..100000 ({cylinders})")
    head = _int(head, "head position")
    if not 0 <= head < cylinders:
        raise ValidationError(f"head {head} outside 0..{cylinders - 1}")
    if not isinstance(requests, (list, tuple)) or not requests:
        raise ValidationError("disk request queue is empty")
    reqs = [_int(r, "disk request") for r in requests]
    for r in reqs:
        if not 0 <= r < cylinders:
            raise ValidationError(f"request {r} outside 0..{cylinders - 1}")
    return reqs, head, cylinders


def validate_scenario(sc):
    if not isinstance(sc, dict):
        raise ValidationError("scenario must be a JSON object")
    for key in ("processes", "quantum", "frames", "banker", "disk", "memory"):
        if key not in sc:
            raise ValidationError(f"scenario is missing section '{key}'")
    out = dict(sc)
    out["processes"] = validate_processes(sc["processes"])
    out["quantum"] = validate_quantum(sc["quantum"])
    out["frames"] = validate_frames(sc["frames"])
    b = sc["banker"]
    if not isinstance(b, dict):
        raise ValidationError("'banker' section must be an object")
    out["banker"] = dict(zip(("available", "max", "allocation"),
                             validate_banker(b.get("available"), b.get("max"), b.get("allocation"))))
    d = sc["disk"]
    if not isinstance(d, dict):
        raise ValidationError("'disk' section must be an object")
    reqs, head, cyl = validate_disk(d.get("requests"), d.get("head"), d.get("cylinders"))
    out["disk"] = {"requests": reqs, "head": head, "cylinders": cyl}
    mem = sc["memory"]
    if not isinstance(mem, dict):
        raise ValidationError("'memory' section must be an object")
    parts, sizes = validate_partitions(mem.get("partitions"), mem.get("process_sizes"))
    out["memory"] = {"partitions": parts, "process_sizes": sizes}
    return out


def read_int(prompt, lo, hi, reader=input):
    """Prompt until a whole number in [lo, hi] is typed. EOF propagates."""
    while True:
        raw = reader(prompt).strip()
        try:
            v = int(raw)
        except ValueError:
            print(f"  ! '{raw}' is not a whole number.")
            continue
        if not lo <= v <= hi:
            print(f"  ! enter a value between {lo} and {hi}.")
            continue
        return v
