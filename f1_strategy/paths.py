"""Central project paths.

All code resolves paths relative to the repository root. No local absolute
paths belong in source files.
"""

from __future__ import annotations

from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = PROJECT_ROOT / "data"
DB_PATH = DATA_DIR / "tyre.db"
F1_DB_PATH = DATA_DIR / "f1.db"
CACHE_DIR = PROJECT_ROOT / "cache"
OPENF1_CACHE_DIR = CACHE_DIR / "openf1"
FASTF1_CACHE_DIR = CACHE_DIR / "fastf1"
LOG_DIR = PROJECT_ROOT / "logs"
ENV_FILES = (PROJECT_ROOT / "credentials.env", PROJECT_ROOT / ".env")
