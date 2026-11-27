"""Capture real OSim sessions and render them as terminal-style PNG screenshots."""
import os
import re
import subprocess
import sys

from PIL import Image, ImageDraw, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "outputs", "screenshots")
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf"
os.makedirs(OUT, exist_ok=True)


def run(args, stdin=None):
    p = subprocess.run(args, input=stdin, capture_output=True, text=True, cwd=ROOT, timeout=180)
    return p.stdout + p.stderr


def render(name, command, text, max_lines=60):
    lines = text.rstrip().split("\n")
    if len(lines) > max_lines:
        lines = lines[:max_lines] + ["... (output truncated for screenshot)"]
    font = ImageFont.truetype(FONT, 15)
    cw, lh = font.getbbox("M")[2], 21
    width = max(max(len(l) for l in lines), len(command) + 2) * cw + 40
    height = (len(lines) + 2) * lh + 60
    img = Image.new("RGB", (max(width, 760), height), (24, 26, 33))
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, img.width, 30], fill=(52, 56, 68))
    for i, c in enumerate([(255, 95, 86), (255, 189, 46), (39, 201, 63)]):
        d.ellipse([12 + i * 20, 9, 24 + i * 20, 21], fill=c)
    d.text((90, 7), "OSim - terminal", fill=(200, 204, 214), font=ImageFont.truetype(FONT, 13))
    y = 42
    d.text((20, y), "$ " + command, fill=(120, 220, 140), font=font)
    y += lh + 6
    for l in lines:
        col = (240, 130, 130) if ("ERROR" in l or "!" in l[:4]) else (220, 224, 232)
        d.text((20, y), l, fill=col, font=font)
        y += lh
    img.save(os.path.join(OUT, name))
    print("saved", name)


py = sys.executable
shots = [
    ("01_menu.png", "python3 main.py", [py, "main.py"], "0\n"),
    ("02_cpu_round_robin.png", "python3 main.py   # option 3 > run one > RR, q=3",
     [py, "main.py"], "3\n1\n4\n3\n0\n"),
    ("03_cpu_compare_all.png", "python3 main.py   # option 3 > compare all, q=4",
     [py, "main.py"], "3\n2\n4\n0\n"),
    ("04_paging_lru_trace.png", "python3 main.py   # option 4 > textbook string, 3 frames, LRU",
     [py, "main.py"], "4\n2\n3\n2\n0\n"),
    ("05_memory_allocation.png", "python3 main.py   # option 5 > best-fit", [py, "main.py"], "5\n2\n0\n"),
    ("06_deadlock_bankers.png", "python3 main.py   # option 6", [py, "main.py"], "6\n0\n"),
    ("07_disk_scheduling.png", "python3 main.py   # option 7", [py, "main.py"], "7\n0\n"),
    ("08_integrated_pipeline.png", "python3 main.py   # option 8", [py, "main.py"], "8\n0\n"),
    ("09_error_handling.png", "python3 main.py   # bad menu input, bad quantum, bad reference string",
     [py, "main.py"], "abc\n99\n3\n1\n4\n0\n4\n4\n1\nfoo\n-4 2\n1 2 3 1\n3\n2\n0\n"),
    ("10_bash_sysinfo.png", "python3 main.py   # option 10 (Python -> Bash)", [py, "main.py"], "10\n0\n"),
    ("11_bash_log_summary.png", "python3 main.py   # option 11 (Python -> Bash)", [py, "main.py"], "11\n0\n"),
]
for name, cmd, args, stdin in shots:
    out = run(args, stdin)
    if name == "01_menu.png":
        out = out.split("Goodbye")[0]
    if name in ("02_cpu_round_robin.png", "03_cpu_compare_all.png", "04_paging_lru_trace.png",
                "05_memory_allocation.png", "06_deadlock_bankers.png", "07_disk_scheduling.png",
                "08_integrated_pipeline.png", "09_error_handling.png", "10_bash_sysinfo.png", "11_bash_log_summary.png"):
        # drop the repeated menu banners so the screenshot shows the module output
        out = re.sub(r"\n?=+ OSim - OS Resource Manager =+\n.*?\n={60,}\n", "\n", out, flags=re.S)
    render(name, cmd, out, max_lines=62)

t = run([py, "-m", "unittest", "discover", "-s", "tests", "-v"])
render("12_unit_tests.png", "python3 -m unittest discover -s tests -v",
       "\n".join(t.rstrip().split("\n")[-22:]), max_lines=30)
