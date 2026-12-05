"""Path resolution helpers supporting both source checkouts and PyInstaller bundles."""

from __future__ import annotations

import sys
from pathlib import Path


def bundle_dir() -> Path:
    """Return the read-only bundle directory (sys._MEIPASS when frozen, else repo root)."""
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        return Path(meipass)
    return Path(__file__).resolve().parents[2]


def app_dir() -> Path:
    """Return the writable application directory (exe folder when frozen, else repo root)."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parents[2]
