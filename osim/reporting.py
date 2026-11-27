"""Reporting layer: text tables, Gantt charts, CSV export, PNG charts, traces."""
import csv
import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from .logger import BASE, log  # noqa: E402

OUT = os.path.join(BASE, "outputs")
TRACES = os.path.join(OUT, "traces")
CHARTS = os.path.join(OUT, "charts")
TABLES = os.path.join(OUT, "tables")


def _ensure():
    for d in (TRACES, CHARTS, TABLES):
        os.makedirs(d, exist_ok=True)


def table(headers, rows, title=None):
    """Return an aligned plain-text table."""
    rows = [[str(c) for c in r] for r in rows]
    w = [max(len(str(h)), *(len(r[i]) for r in rows)) if rows else len(str(h))
         for i, h in enumerate(headers)]
    line = "+-" + "-+-".join("-" * x for x in w) + "-+"
    out = [title] if title else []
    out += [line, "| " + " | ".join(str(h).ljust(w[i]) for i, h in enumerate(headers)) + " |", line]
    out += ["| " + " | ".join(c.ljust(w[i]) for i, c in enumerate(r)) + " |" for r in rows]
    out.append(line)
    return "\n".join(out)


def gantt_text(gantt):
    """ASCII Gantt chart with a time ruler."""
    bar, ruler = "|", f"{gantt[0][1]:<2}"
    for pid, s, e in gantt:
        width = max(len(pid) + 2, (e - s))
        bar += pid.center(width) + "|"
        ruler += " " * (width + 1 - len(str(e))) + str(e)
    return bar + "\n" + ruler


def schedule_report(res):
    head = ["PID", "Arr", "Burst", "Prio", "Start", "Done", "TAT", "Wait", "Resp"]
    rows = [[r["pid"], r["arrival"], r["burst"], r["priority"], r["start"],
             r["completion"], r["turnaround"], r["waiting"], r["response"]]
            for r in res["rows"]]
    q = f" (q={res['quantum']})" if res["quantum"] else ""
    txt = [f"=== CPU scheduling: {res['algorithm']}{q} ===",
           table(head, rows), "", "Gantt chart:", gantt_text(res["gantt"]), "",
           f"Avg waiting    : {res['avg_waiting']}",
           f"Avg turnaround : {res['avg_turnaround']}",
           f"Avg response   : {res['avg_response']}",
           f"Context switches: {res['context_switches']}   "
           f"CPU utilisation: {res['cpu_utilisation']}%   Throughput: {res['throughput']}/unit"]
    return "\n".join(txt)


def paging_report(res, limit=None):
    rows = []
    for t in res["trace"][:limit]:
        rows.append([t["step"], t["ref"], " ".join(str(f) for f in t["frames"]),
                     "FAULT" if t["fault"] else "hit",
                     "-" if t["victim"] is None else t["victim"]])
    txt = [f"=== Page replacement: {res['algorithm']}, {res['frames']} frames ===",
           table(["Step", "Ref", "Frames", "Result", "Evicted"], rows),
           f"Faults: {res['faults']}  Hits: {res['hits']}  "
           f"Hit ratio: {res['hit_ratio']}%  Fault rate: {res['fault_rate']}%"]
    return "\n".join(txt)


def allocation_report(res):
    rows = [[p["process"], p["size"], p["partition"] or "NOT PLACED",
             "-" if p["waste"] is None else p["waste"]] for p in res["placement"]]
    return "\n".join([
        f"=== Partition allocation: {res['strategy']}-fit ===",
        table(["Process", "Size", "Partition", "Wasted"], rows),
        f"Internal fragmentation: {res['internal_fragmentation']}   "
        f"Utilisation: {res['utilisation']}%   Unplaced: {res['unplaced'] or 'none'}"])


def safety_report(res):
    lines = ["=== Banker's safety algorithm ==="]
    rows = [[s["process"], s["need"], s["work_before"], s["work_after"]] for s in res["steps"]]
    if rows:
        lines.append(table(["Run", "Need", "Work before", "Work after"], rows))
    if res["safe"]:
        lines.append("SAFE state. Safe sequence: " + " -> ".join(res["sequence"]))
    else:
        lines.append("UNSAFE state. Processes that cannot finish: " + ", ".join(res["stuck"]))
    return "\n".join(lines)


def disk_report(res):
    return "\n".join([
        f"=== Disk scheduling: {res['algorithm']} (head {res['head']}, "
        f"{res['cylinders']} cylinders) ===",
        "Head path     : " + " -> ".join(str(x) for x in res["path"]),
        "Service order : " + ", ".join(str(x) for x in res["service_order"]),
        f"Total movement: {res['total_movement']} cylinders "
        f"(avg seek {res['avg_seek']})"])


# ---------------------------------------------------------------- files
def save_csv(name, headers, rows):
    _ensure()
    path = os.path.join(TABLES, name)
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(headers)
        w.writerows(rows)
    log(f"CSV written: {os.path.relpath(path, BASE)}")
    return path


def save_trace(name, text):
    _ensure()
    path = os.path.join(TRACES, name)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text.rstrip() + "\n")
    log(f"trace written: {os.path.relpath(path, BASE)}")
    return path


def bar_chart(filename, title, categories, series, ylabel, xlabel=""):
    """Grouped bar chart. series = {label: [values per category]}."""
    _ensure()
    fig, ax = plt.subplots(figsize=(9, 4.8))
    n = len(series)
    width = 0.8 / n
    for k, (label, vals) in enumerate(series.items()):
        xs = [i + (k - (n - 1) / 2) * width for i in range(len(categories))]
        bars = ax.bar(xs, vals, width, label=label)
        for b, v in zip(bars, vals):
            ax.annotate(f"{v:g}", (b.get_x() + b.get_width() / 2, b.get_height()),
                        ha="center", va="bottom", fontsize=7)
    ax.set_xticks(range(len(categories)))
    ax.set_xticklabels(categories)
    ax.set_title(title, fontweight="bold")
    ax.set_ylabel(ylabel)
    ax.set_xlabel(xlabel)
    ax.legend(fontsize=8, ncol=min(n, 6))
    ax.grid(axis="y", alpha=0.3)
    fig.tight_layout()
    path = os.path.join(CHARTS, filename)
    fig.savefig(path, dpi=130)
    plt.close(fig)
    log(f"chart written: {os.path.relpath(path, BASE)}")
    return path


def line_chart(filename, title, xs, series, ylabel, xlabel):
    _ensure()
    fig, ax = plt.subplots(figsize=(8, 4.6))
    for label, vals in series.items():
        ax.plot(xs, vals, marker="o", label=label)
    ax.set_xticks(xs)
    ax.set_title(title, fontweight="bold")
    ax.set_ylabel(ylabel)
    ax.set_xlabel(xlabel)
    ax.legend(fontsize=8)
    ax.grid(alpha=0.3)
    fig.tight_layout()
    path = os.path.join(CHARTS, filename)
    fig.savefig(path, dpi=130)
    plt.close(fig)
    log(f"chart written: {os.path.relpath(path, BASE)}")
    return path


def head_path_chart(filename, title, path_points, cylinders):
    _ensure()
    fig, ax = plt.subplots(figsize=(8, 4.2))
    ax.plot(path_points, range(len(path_points)), marker="o", color="tab:blue")
    ax.invert_yaxis()
    ax.set_xlim(0, cylinders - 1)
    ax.set_xlabel("Cylinder")
    ax.set_ylabel("Service step")
    ax.set_title(title, fontweight="bold")
    ax.grid(alpha=0.3)
    fig.tight_layout()
    path = os.path.join(CHARTS, filename)
    fig.savefig(path, dpi=130)
    plt.close(fig)
    log(f"chart written: {os.path.relpath(path, BASE)}")
    return path
