"""Python -> Bash integration. Scripts live in ./bash and are run with a timeout."""
import os
import subprocess

from .logger import BASE, log

BASH_DIR = os.path.join(BASE, "bash")


class BashError(RuntimeError):
    """A Bash helper failed, timed out or was not found."""


def run_script(name, *args, timeout=15):
    path = os.path.join(BASH_DIR, name)
    if not os.path.isfile(path):
        log(f"bash script missing: {name}", "ERROR")
        raise BashError(f"script not found: {name}")
    try:
        proc = subprocess.run(["bash", path, *map(str, args)], capture_output=True,
                              text=True, timeout=timeout, cwd=BASE)
    except subprocess.TimeoutExpired:
        log(f"bash script timed out: {name}", "ERROR")
        raise BashError(f"{name} timed out after {timeout}s")
    except OSError as exc:
        log(f"bash could not start {name}: {exc}", "ERROR")
        raise BashError(f"could not start bash: {exc}")
    if proc.returncode != 0:
        msg = (proc.stderr or proc.stdout).strip() or f"exit code {proc.returncode}"
        log(f"bash script {name} failed: {msg}", "ERROR")
        raise BashError(f"{name} failed: {msg}")
    log(f"bash script ran: {name} {' '.join(map(str, args))}".strip())
    return proc.stdout


def system_info():
    return run_script("sysinfo.sh")


def log_summary(logfile=None):
    from .logger import LOG_FILE
    return run_script("log_summary.sh", logfile or LOG_FILE)
