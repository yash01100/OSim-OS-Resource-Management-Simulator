"""Single activity logger shared by every module (Phase 4: activity logging)."""
import logging
import os

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOG_DIR = os.path.join(BASE, "logs")
LOG_FILE = os.path.join(LOG_DIR, "activity.log")

_logger = None


def get_logger():
    global _logger
    if _logger is None:
        os.makedirs(LOG_DIR, exist_ok=True)
        _logger = logging.getLogger("osim")
        _logger.setLevel(logging.INFO)
        _logger.propagate = False
        if not _logger.handlers:
            h = logging.FileHandler(LOG_FILE, encoding="utf-8")
            h.setFormatter(logging.Formatter("%(asctime)s | %(levelname)-7s | %(message)s"))
            _logger.addHandler(h)
    return _logger


def log(msg, level="INFO"):
    getattr(get_logger(), level.lower())(msg)
