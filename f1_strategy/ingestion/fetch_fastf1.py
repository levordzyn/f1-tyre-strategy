#!/usr/bin/env python
"""
FastF1 ingestion pipeline (primary telemetry source).

Fetches race sessions for 2022-2026 into data/tyre.db with deterministic
session keys, correct metadata, and high-frequency telemetry.

Usage (from the repository root):
    python -m f1_strategy.ingestion.fetch_fastf1                          # Fetch missing races
    python -m f1_strategy.ingestion.fetch_fastf1 --year 2024              # One season
    python -m f1_strategy.ingestion.fetch_fastf1 --year 2024 --round 1    # One race
    python -m f1_strategy.ingestion.fetch_fastf1 --update                 # Re-check incomplete
    python -m f1_strategy.ingestion.fetch_fastf1 --force                  # Re-fetch completed
    python -m f1_strategy.ingestion.fetch_fastf1 --list-only              # List races
    python -m f1_strategy.ingestion.fetch_fastf1 --full-telemetry         # Store telemetry
    python -m f1_strategy.ingestion.fetch_fastf1 --max-laps-per-driver 0 --full-telemetry
    python -m f1_strategy.ingestion.fetch_fastf1 --laps-only              # No telemetry
    python -m f1_strategy.ingestion.fetch_fastf1 --rounds 1,2,3,4 --force # Repair rounds
    python -m f1_strategy.ingestion.fetch_fastf1 --check                  # Integrity report
    python -m f1_strategy.ingestion.fetch_fastf1 --repair                 # Repair metadata
"""
from __future__ import annotations

import argparse
import os
import sqlite3
import sys
import time
import warnings
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Dict, Iterable, Iterator, List, Optional, Sequence, Tuple

from f1_strategy.paths import (
    DB_PATH as DEFAULT_DB_PATH,
    FASTF1_CACHE_DIR as DEFAULT_CACHE_DIR,
    ENV_FILES,
)

DB_TIMEOUT = 60.0
DEFAULT_STALE_HOURS = 6.0


def _load_environment() -> Optional[Path]:
    """Load F1 credentials before FastF1 is imported.

    FastF1 reads F1_USERNAME/F1_PASSWORD from the process environment. Secrets
    stay in credentials.env (or .env) and are never copied into source files.
    """
    try:
        from dotenv import load_dotenv
    except ImportError:
        return None

    for path in ENV_FILES:
        if not path.is_file():
            continue
        load_dotenv(path, override=False)
        for key in ("F1_USERNAME", "F1_PASSWORD"):
            value = os.getenv(key)
            if value:
                os.environ[key] = value.strip()
        if os.getenv("F1_USERNAME") and os.getenv("F1_PASSWORD"):
            return path
    return None


ENV_FILE_USED = _load_environment()

import fastf1  # noqa: E402  (must be imported after credentials are loaded)
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

warnings.filterwarnings("ignore", category=FutureWarning)

CACHE_DIR = DEFAULT_CACHE_DIR
DB_PATH = DEFAULT_DB_PATH


def _configure_cache(cache_dir: Path) -> None:
    cache_dir.mkdir(parents=True, exist_ok=True)
    try:
        fastf1.Cache.configure(cache_dir=str(cache_dir))
    except AttributeError:  # FastF1 < 3.4
        fastf1.Cache.enable_cache(str(cache_dir))


_configure_cache(CACHE_DIR)


@contextmanager
def get_db_connection(db_path: Optional[Path] = None) -> Iterator[sqlite3.Connection]:
    path = Path(db_path or DB_PATH)
    con = sqlite3.connect(str(path), timeout=DB_TIMEOUT)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA busy_timeout = 60000")
    con.execute("PRAGMA journal_mode = WAL")
    con.execute("PRAGMA synchronous = NORMAL")
    con.execute("PRAGMA foreign_keys = ON")
    try:
        yield con
    finally:
        con.close()


def session_key_for(year: int, round_num: int) -> int:
    """Deterministic session key shared by every process and every table."""
    return int(year) * 1000 + int(round_num)


def _ensure_column(
    con: sqlite3.Connection, table: str, column: str, declaration: str
) -> None:
    existing = {row["name"] for row in con.execute(f"PRAGMA table_info({table})")}
    if column not in existing:
        con.execute(f"ALTER TABLE {table} ADD COLUMN {column} {declaration}")


def _child_tables() -> Tuple[str, ...]:
    return (
        "fastf1_telemetry",
        "fastf1_laps",
        "fastf1_stints",
        "fastf1_lap_telemetry_stats",
    )


def migrate_session_keys(db_path: Optional[Path] = None) -> int:
    """Convert legacy randomized hash keys to deterministic keys.

    Runs with foreign keys disabled because the parent key moves before the
    child rows. All updates happen in one transaction.
    """
    path = Path(db_path or DB_PATH)
    con = sqlite3.connect(str(path), timeout=DB_TIMEOUT)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA busy_timeout = 60000")
    con.execute("PRAGMA foreign_keys = OFF")
    changed = 0
    try:
        sessions = list(
            con.execute(
                "SELECT id, year, round, session_name, session_key "
                "FROM fastf1_sessions"
            )
        )
        for row in sessions:
            old_key = int(row["session_key"])
            new_key = session_key_for(int(row["year"]), int(row["round"]))
            if old_key == new_key:
                continue

            target = con.execute(
                "SELECT id FROM fastf1_sessions WHERE session_key=? AND id<>?",
                (new_key, row["id"]),
            ).fetchone()
            if target is not None:
                for table in _child_tables():
                    con.execute(
                        f"UPDATE OR IGNORE {table} SET session_key=? "
                        f"WHERE session_key=?",
                        (new_key, old_key),
                    )
                    con.execute(
                        f"DELETE FROM {table} WHERE session_key=?", (old_key,)
                    )
                con.execute(
                    "DELETE FROM fastf1_sessions WHERE id=?", (row["id"],)
                )
            else:
                con.execute(
                    "UPDATE fastf1_sessions SET session_key=? WHERE id=?",
                    (new_key, row["id"]),
                )
                for table in _child_tables():
                    con.execute(
                        f"UPDATE {table} SET session_key=? WHERE session_key=?",
                        (new_key, old_key),
                    )
            changed += 1
        con.commit()
    except Exception:
        con.rollback()
        raise
    finally:
        con.close()
    return changed


def init_fastf1_tables(db_path: Optional[Path] = None) -> None:
    """Create/upgrade FastF1 tables and indexes."""
    with get_db_connection(db_path) as con:
        con.executescript(
            """
            CREATE TABLE IF NOT EXISTS fastf1_sessions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                year INTEGER,
                round INTEGER,
                event_name TEXT,
                session_name TEXT,
                session_key INTEGER UNIQUE,
                date_start TEXT,
                circuit_key INTEGER,
                circuit_short_name TEXT,
                country_code TEXT,
                location TEXT,
                total_laps INTEGER,
                scheduled_distance INTEGER,
                created_at TEXT DEFAULT (datetime('now')),
                UNIQUE(year, round, session_name)
            );

            CREATE TABLE IF NOT EXISTS fastf1_laps (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                session_key INTEGER,
                driver_number INTEGER,
                lap_number INTEGER,
                lap_time REAL,
                sector1_time REAL,
                sector2_time REAL,
                sector3_time REAL,
                sector1_session_time REAL,
                sector2_session_time REAL,
                sector3_session_time REAL,
                speed_trap_speed REAL,
                compound TEXT,
                tyre_life INTEGER,
                fresh_tyre BOOLEAN,
                team TEXT,
                driver TEXT,
                tyre_age_at_start INTEGER,
                stint_number INTEGER,
                is_pit_out_lap BOOLEAN,
                track_status INTEGER,
                created_at TEXT DEFAULT (datetime('now')),
                FOREIGN KEY(session_key) REFERENCES fastf1_sessions(session_key),
                UNIQUE(session_key, driver_number, lap_number)
            );

            CREATE TABLE IF NOT EXISTS fastf1_telemetry (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                session_key INTEGER,
                driver_number INTEGER,
                lap_number INTEGER,
                date REAL,
                rpm REAL,
                speed REAL,
                throttle REAL,
                brake REAL,
                gear INTEGER,
                drs INTEGER,
                distance REAL,
                x REAL,
                y REAL,
                z REAL,
                source TEXT DEFAULT 'fastf1',
                created_at TEXT DEFAULT (datetime('now')),
                FOREIGN KEY(session_key) REFERENCES fastf1_sessions(session_key),
                UNIQUE(session_key, driver_number, lap_number, date)
            );

            CREATE TABLE IF NOT EXISTS fastf1_stints (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                session_key INTEGER,
                driver_number INTEGER,
                stint_number INTEGER,
                compound TEXT,
                lap_start INTEGER,
                lap_end INTEGER,
                tyre_age_at_start INTEGER,
                tyre_age_at_end INTEGER,
                stint_length INTEGER,
                created_at TEXT DEFAULT (datetime('now')),
                FOREIGN KEY(session_key) REFERENCES fastf1_sessions(session_key),
                UNIQUE(session_key, driver_number, stint_number)
            );

            CREATE TABLE IF NOT EXISTS fastf1_lap_telemetry_stats (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                session_key INTEGER,
                driver_number INTEGER,
                lap_number INTEGER,
                rpm_mean REAL,
                rpm_max REAL,
                rpm_min REAL,
                speed_mean REAL,
                speed_max REAL,
                speed_min REAL,
                throttle_mean REAL,
                throttle_max REAL,
                brake_mean REAL,
                brake_max REAL,
                gear_mean REAL,
                drs_activations INTEGER,
                distance REAL,
                created_at TEXT DEFAULT (datetime('now')),
                FOREIGN KEY(session_key) REFERENCES fastf1_sessions(session_key),
                UNIQUE(session_key, driver_number, lap_number)
            );

            CREATE TABLE IF NOT EXISTS fastf1_fetch_log (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                year INTEGER,
                round INTEGER,
                session_name TEXT,
                status TEXT,
                laps_fetched INTEGER,
                telemetry_points INTEGER,
                error_message TEXT,
                started_at TEXT,
                completed_at TEXT,
                UNIQUE(year, round, session_name)
            );

            CREATE INDEX IF NOT EXISTS idx_fastf1_laps_session_driver
                ON fastf1_laps(session_key, driver_number);
            CREATE INDEX IF NOT EXISTS idx_fastf1_laps_session_lap
                ON fastf1_laps(session_key, lap_number);
            CREATE INDEX IF NOT EXISTS idx_fastf1_stints_session_driver
                ON fastf1_stints(session_key, driver_number);
            CREATE INDEX IF NOT EXISTS idx_fastf1_telemetry_session_driver_lap
                ON fastf1_telemetry(session_key, driver_number, lap_number);
            CREATE INDEX IF NOT EXISTS idx_fastf1_telemetry_session_driver
                ON fastf1_telemetry(session_key, driver_number);
            """
        )
        _ensure_column(con, "fastf1_sessions", "official_event_name", "TEXT")
        _ensure_column(con, "fastf1_sessions", "event_format", "TEXT")
        _ensure_column(con, "fastf1_laps", "track_status_text", "TEXT")
        _ensure_column(con, "fastf1_laps", "is_accurate", "BOOLEAN")
        _ensure_column(con, "fastf1_laps", "deleted", "BOOLEAN")
        con.commit()

    changed = migrate_session_keys(db_path)
    if changed:
        print(f"[OK] Migrated {changed} legacy session key(s) to deterministic keys")


def log_fetch_start(
    year: int, round_num: int, session_name: str = "Race",
    db_path: Optional[Path] = None,
) -> None:
    with get_db_connection(db_path) as con:
        con.execute(
            """
            INSERT INTO fastf1_fetch_log
                (year, round, session_name, status, started_at, completed_at,
                 error_message)
            VALUES (?, ?, ?, 'running', datetime('now'), NULL, NULL)
            ON CONFLICT(year, round, session_name) DO UPDATE SET
                status='running',
                started_at=datetime('now'),
                completed_at=NULL,
                error_message=NULL
            """,
            (year, round_num, session_name),
        )
        con.commit()


def log_fetch_complete(
    year: int,
    round_num: int,
    session_name: str = "Race",
    status: str = "completed",
    laps_fetched: int = 0,
    telemetry_points: int = 0,
    error_message: Optional[str] = None,
    db_path: Optional[Path] = None,
) -> None:
    with get_db_connection(db_path) as con:
        con.execute(
            """
            UPDATE fastf1_fetch_log
            SET status=?, laps_fetched=?, telemetry_points=?,
                error_message=?, completed_at=datetime('now')
            WHERE year=? AND round=? AND session_name=?
            """,
            (
                status,
                laps_fetched,
                telemetry_points,
                error_message,
                year,
                round_num,
                session_name,
            ),
        )
        con.commit()


def recover_stale_running(
    stale_hours: float = DEFAULT_STALE_HOURS,
    db_path: Optional[Path] = None,
) -> int:
    with get_db_connection(db_path) as con:
        cur = con.execute(
            """
            UPDATE fastf1_fetch_log
            SET status='failed',
                error_message=COALESCE(
                    error_message, 'stale running state recovered automatically'
                ),
                completed_at=datetime('now')
            WHERE status='running'
              AND (started_at IS NULL OR datetime(started_at) < datetime('now', ?))
            """,
            (f"-{float(stale_hours):g} hours",),
        )
        con.commit()
        return cur.rowcount


def get_completed_sessions(db_path: Optional[Path] = None) -> set:
    with get_db_connection(db_path) as con:
        rows = con.execute(
            "SELECT year, round, session_name FROM fastf1_fetch_log "
            "WHERE status='completed'"
        )
        return {(int(r[0]), int(r[1]), r[2]) for r in rows}


def session_is_complete(
    year: int,
    round_num: int,
    session_name: str = "Race",
    db_path: Optional[Path] = None,
    require_telemetry: bool = False,
) -> bool:
    key = session_key_for(year, round_num)
    with get_db_connection(db_path) as con:
        log = con.execute(
            "SELECT status, laps_fetched, telemetry_points "
            "FROM fastf1_fetch_log "
            "WHERE year=? AND round=? AND session_name=?",
            (year, round_num, session_name),
        ).fetchone()
        if log is None or log["status"] != "completed":
            return False
        lap_count = con.execute(
            "SELECT COUNT(*) FROM fastf1_laps WHERE session_key=?", (key,)
        ).fetchone()[0]
        expected = int(log["laps_fetched"] or 0)
        if lap_count <= 0 or lap_count < expected:
            return False
        if require_telemetry and int(log["telemetry_points"] or 0) <= 0:
            return False
        return True


def _num(value: Any) -> Optional[float]:
    if value is None:
        return None
    try:
        if pd.isna(value):
            return None
    except (TypeError, ValueError):
        pass
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _int(value: Any) -> Optional[int]:
    number = _num(value)
    return None if number is None else int(number)


def _seconds(value: Any) -> Optional[float]:
    if value is None:
        return None
    try:
        if pd.isna(value):
            return None
    except (TypeError, ValueError):
        pass
    if hasattr(value, "total_seconds"):
        try:
            return float(value.total_seconds())
        except (TypeError, ValueError):
            return None
    return _num(value)


def _timestamp(value: Any) -> Optional[float]:
    if value is None:
        return None
    try:
        if pd.isna(value):
            return None
    except (TypeError, ValueError):
        pass
    try:
        return float(pd.Timestamp(value).timestamp())
    except (TypeError, ValueError, OverflowError):
        return None


def _text(value: Any) -> Optional[str]:
    if value is None:
        return None
    try:
        if pd.isna(value):
            return None
    except (TypeError, ValueError):
        pass
    text = str(value).strip()
    if not text or text.lower() in {"none", "nan", "nat", "<na>"}:
        return None
    return text


def _bool(value: Any) -> Optional[bool]:
    if value is None:
        return None
    try:
        if pd.isna(value):
            return None
    except (TypeError, ValueError):
        pass
    return bool(value)


def _event_metadata(
    session: Any, laps: pd.DataFrame
) -> Dict[str, Any]:
    event = session.event

    def field(name: str, default: Any = None) -> Any:
        try:
            value = event.get(name, default)
        except AttributeError:
            value = getattr(event, name, default)
        return value

    date_value = field("Session5DateUtc")
    if date_value is None:
        date_value = field("Session5Date")
    date_start = None
    if date_value is not None:
        try:
            if not pd.isna(date_value):
                date_start = pd.Timestamp(date_value).isoformat()
        except (TypeError, ValueError):
            date_start = None

    total_laps = None
    if not laps.empty:
        total_laps = _int(laps["LapNumber"].max())

    location = _text(field("Location"))
    country = _text(field("Country"))
    return {
        "year": int(field("year", session.event.year)),
        "round": int(field("RoundNumber", session.event.RoundNumber)),
        "event_name": _text(field("EventName")),
        "official_event_name": _text(field("OfficialEventName")),
        "event_format": _text(field("EventFormat")),
        "session_name": "Race",
        "session_key": session_key_for(
            int(field("year", session.event.year)),
            int(field("RoundNumber", session.event.RoundNumber)),
        ),
        "date_start": date_start,
        "circuit_key": None,
        "circuit_short_name": location,
        "country_code": country,
        "location": location,
        "total_laps": total_laps,
        "scheduled_distance": None,
    }


def _prepare_laps(laps: pd.DataFrame) -> pd.DataFrame:
    laps = laps.copy()
    laps["DriverNumber"] = pd.to_numeric(
        laps["DriverNumber"], errors="coerce"
    )
    laps["LapNumber"] = pd.to_numeric(laps["LapNumber"], errors="coerce")
    laps = laps.dropna(subset=["DriverNumber", "LapNumber"]).copy()
    laps["DriverNumber"] = laps["DriverNumber"].astype(int)
    laps["LapNumber"] = laps["LapNumber"].astype(int)

    if "Stint" not in laps.columns:
        laps["Stint"] = np.nan
    laps["Stint"] = pd.to_numeric(laps["Stint"], errors="coerce")

    stint_start_age: Dict[Tuple[int, int], Optional[int]] = {}
    for driver, group in laps.groupby("DriverNumber"):
        group = group.sort_values("LapNumber")
        current_stint: Optional[int] = None
        current_age: Optional[int] = None
        for row in group.itertuples(index=False):
            stint = _int(getattr(row, "Stint", None))
            tyre_life = _int(getattr(row, "TyreLife", None))
            if stint != current_stint:
                current_stint = stint
                current_age = tyre_life
            stint_start_age[(int(driver), int(row.LapNumber))] = current_age

    laps["TyreAgeAtStart"] = [
        stint_start_age.get((int(driver), int(lap)), None)
        for driver, lap in zip(laps["DriverNumber"], laps["LapNumber"])
    ]
    return laps.sort_values(["DriverNumber", "LapNumber"]).reset_index(drop=True)


def _select_laps(
    laps: pd.DataFrame,
    max_laps_per_driver: int,
    telemetry_sample_rate: int,
    full_telemetry: bool,
) -> Tuple[set, set]:
    full: set = set()
    stats: set = set()
    sample_rate = max(1, int(telemetry_sample_rate))

    for driver, group in laps.groupby("DriverNumber"):
        group = group.sort_values("LapNumber")
        if full_telemetry:
            selected = (
                group
                if max_laps_per_driver <= 0
                else group.head(max_laps_per_driver)
            )
            full.update(
                (int(driver), int(lap)) for lap in selected["LapNumber"]
            )

        stats_group = (
            group
            if max_laps_per_driver <= 0
            else group.head(max_laps_per_driver)
        )
        for lap in stats_group["LapNumber"]:
            if (int(lap) - 1) % sample_rate == 0:
                stats.add((int(driver), int(lap)))

    return full, stats


def _telemetry_value(row: Any, name: str) -> Any:
    return getattr(row, name, None)


def _build_stints(laps: pd.DataFrame, session_key: int) -> List[Tuple]:
    rows: List[Tuple] = []
    for driver, group in laps.groupby("DriverNumber"):
        group = group.sort_values("LapNumber").reset_index(drop=True)
        if group.empty:
            continue

        if group["Stint"].notna().any():
            stint_ids = group["Stint"].ffill().bfill()
        else:
            ids: List[int] = []
            current = 1
            previous = None
            for compound in group["Compound"]:
                compound_text = _text(compound)
                if previous is not None and compound_text != previous:
                    current += 1
                ids.append(current)
                previous = compound_text
            stint_ids = pd.Series(ids)

        for stint_number, stint_group in group.groupby(stint_ids):
            stint_group = stint_group.sort_values("LapNumber")
            lap_start = int(stint_group["LapNumber"].min())
            lap_end = int(stint_group["LapNumber"].max())
            compound_values = stint_group["Compound"].dropna()
            compound = (
                _text(compound_values.iloc[0])
                if not compound_values.empty
                else None
            )
            rows.append(
                (
                    session_key,
                    int(driver),
                    int(stint_number),
                    compound,
                    lap_start,
                    lap_end,
                    _int(stint_group["TyreLife"].iloc[0]),
                    _int(stint_group["TyreLife"].iloc[-1]),
                    lap_end - lap_start + 1,
                )
            )
    return rows


def _build_lap_rows(
    laps: pd.DataFrame, session_key: int
) -> List[Tuple]:
    rows: List[Tuple] = []
    for row in laps.itertuples(index=False):
        track_status = _text(getattr(row, "TrackStatus", None))
        rows.append(
            (
                session_key,
                int(row.DriverNumber),
                int(row.LapNumber),
                _seconds(getattr(row, "LapTime", None)),
                _seconds(getattr(row, "Sector1Time", None)),
                _seconds(getattr(row, "Sector2Time", None)),
                _seconds(getattr(row, "Sector3Time", None)),
                _seconds(getattr(row, "Sector1SessionTime", None)),
                _seconds(getattr(row, "Sector2SessionTime", None)),
                _seconds(getattr(row, "Sector3SessionTime", None)),
                _num(getattr(row, "SpeedST", None)),
                _text(getattr(row, "Compound", None)),
                _int(getattr(row, "TyreLife", None)),
                _bool(getattr(row, "FreshTyre", None)),
                _text(getattr(row, "Team", None)),
                _text(getattr(row, "Driver", None)),
                _int(getattr(row, "TyreAgeAtStart", None)),
                _int(getattr(row, "Stint", None)),
                bool(pd.notna(getattr(row, "PitOutTime", None))),
                _int(track_status),
                track_status,
                _bool(getattr(row, "IsAccurate", None)),
                _bool(getattr(row, "Deleted", None)),
            )
        )
    return rows


def _telemetry_stats(
    telemetry: pd.DataFrame,
    session_key: int,
    driver: int,
    lap: int,
) -> Tuple:
    drs = pd.to_numeric(
        telemetry.get("DRS", pd.Series(dtype=float)), errors="coerce"
    ).fillna(0)
    drs_open = drs >= 10
    activations = int(
        (drs_open & ~drs_open.shift(fill_value=False)).sum()
    )

    def series(name: str) -> pd.Series:
        if name not in telemetry.columns:
            return pd.Series(dtype=float)
        return pd.to_numeric(telemetry[name], errors="coerce")

    rpm = series("RPM")
    speed = series("Speed")
    throttle = series("Throttle")
    brake = series("Brake")
    gear = series("nGear")
    distance = series("Distance")

    return (
        session_key,
        driver,
        lap,
        _num(rpm.mean()),
        _num(rpm.max()),
        _num(rpm.min()),
        _num(speed.mean()),
        _num(speed.max()),
        _num(speed.min()),
        _num(throttle.mean()),
        _num(throttle.max()),
        _num(brake.mean()),
        _num(brake.max()),
        _num(gear.mean()),
        activations,
        _num(distance.max()) if not distance.empty else None,
    )


def fetch_session_data(
    year: int,
    round_num: int,
    session_name: str = "Race",
    max_laps_per_driver: int = 10,
    telemetry_sample_rate: int = 5,
    full_telemetry: bool = False,
    include_telemetry: bool = True,
) -> Dict[str, Any]:
    """Load one race and build database-ready rows."""
    print(f"\n  Fetching {year} Round {round_num} ({session_name})...")

    try:
        session = fastf1.get_session(year, round_num, "R")
        # Weather and race-control messages are not stored by this pipeline.
        # Skipping them avoids unnecessary downloads without losing any field.
        session.load(
            laps=True,
            telemetry=include_telemetry,
            weather=False,
            messages=False,
        )
    except Exception as exc:
        return {"status": "error", "error": f"Failed to load session: {exc}"}

    laps = session.laps.copy()
    if laps.empty:
        return {"status": "error", "error": "No laps found"}

    laps = _prepare_laps(laps)
    if laps.empty:
        return {"status": "error", "error": "No valid laps after normalization"}

    meta = _event_metadata(session, laps)
    session_key = int(meta["session_key"])
    if include_telemetry:
        full_laps, stats_laps = _select_laps(
            laps,
            max_laps_per_driver=max_laps_per_driver,
            telemetry_sample_rate=telemetry_sample_rate,
            full_telemetry=full_telemetry,
        )
        requested_laps = sorted(full_laps | stats_laps)
    else:
        full_laps, stats_laps = set(), set()
        requested_laps = []

    telemetry_rows: List[Tuple] = []
    stats_rows: List[Tuple] = []
    warnings_list: List[str] = []
    missing_telemetry = 0

    for index, (driver, lap_number) in enumerate(requested_laps, start=1):
        try:
            telemetry = (
                session.laps.pick_drivers(driver)
                .pick_laps(lap_number)
                .get_telemetry()
            )
        except Exception as exc:
            missing_telemetry += 1
            warnings_list.append(
                f"driver {driver} lap {lap_number}: telemetry load failed: {exc}"
            )
            continue

        if telemetry is None or telemetry.empty:
            missing_telemetry += 1
            warnings_list.append(
                f"driver {driver} lap {lap_number}: no telemetry samples"
            )
            continue

        try:
            telemetry = telemetry.add_distance()
        except Exception as exc:
            warnings_list.append(
                f"driver {driver} lap {lap_number}: add_distance failed: {exc}"
            )

        if (driver, lap_number) in full_laps:
            for sample in telemetry.itertuples(index=False):
                date = _timestamp(_telemetry_value(sample, "Date"))
                if date is None:
                    continue
                telemetry_rows.append(
                    (
                        session_key,
                        driver,
                        lap_number,
                        date,
                        _num(_telemetry_value(sample, "RPM")),
                        _num(_telemetry_value(sample, "Speed")),
                        _num(_telemetry_value(sample, "Throttle")),
                        _num(_telemetry_value(sample, "Brake")),
                        _int(_telemetry_value(sample, "nGear")),
                        _int(_telemetry_value(sample, "DRS")),
                        _num(_telemetry_value(sample, "Distance")),
                        _num(_telemetry_value(sample, "X")),
                        _num(_telemetry_value(sample, "Y")),
                        _num(_telemetry_value(sample, "Z")),
                        "fastf1",
                    )
                )

        if (driver, lap_number) in stats_laps:
            stats_rows.append(
                _telemetry_stats(telemetry, session_key, driver, lap_number)
            )

        if index % 20 == 0:
            print(
                f"    ... {index}/{len(requested_laps)} laps processed, "
                f"{len(telemetry_rows):,} telemetry points"
            )

    lap_rows = _build_lap_rows(laps, session_key)
    stint_rows = _build_stints(laps, session_key)

    return {
        "status": "success",
        "meta": meta,
        "laps_rows": lap_rows,
        "telemetry_rows": telemetry_rows,
        "stats_rows": stats_rows,
        "stints_rows": stint_rows,
        "laps_count": len(lap_rows),
        "telemetry_points": len(telemetry_rows),
        "stats_count": len(stats_rows),
        "stints_count": len(stint_rows),
        "missing_telemetry": missing_telemetry,
        "warnings": warnings_list,
    }


SESSION_COLUMNS = (
    "year",
    "round",
    "event_name",
    "official_event_name",
    "event_format",
    "session_name",
    "session_key",
    "date_start",
    "circuit_key",
    "circuit_short_name",
    "country_code",
    "location",
    "total_laps",
    "scheduled_distance",
)

LAP_SQL = """
INSERT INTO fastf1_laps
    (session_key, driver_number, lap_number, lap_time, sector1_time,
     sector2_time, sector3_time, sector1_session_time, sector2_session_time,
     sector3_session_time, speed_trap_speed, compound, tyre_life, fresh_tyre,
     team, driver, tyre_age_at_start, stint_number, is_pit_out_lap,
     track_status, track_status_text, is_accurate, deleted)
VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
ON CONFLICT(session_key, driver_number, lap_number) DO UPDATE SET
    lap_time=excluded.lap_time,
    sector1_time=excluded.sector1_time,
    sector2_time=excluded.sector2_time,
    sector3_time=excluded.sector3_time,
    sector1_session_time=excluded.sector1_session_time,
    sector2_session_time=excluded.sector2_session_time,
    sector3_session_time=excluded.sector3_session_time,
    speed_trap_speed=excluded.speed_trap_speed,
    compound=excluded.compound,
    tyre_life=excluded.tyre_life,
    fresh_tyre=excluded.fresh_tyre,
    team=excluded.team,
    driver=excluded.driver,
    tyre_age_at_start=excluded.tyre_age_at_start,
    stint_number=excluded.stint_number,
    is_pit_out_lap=excluded.is_pit_out_lap,
    track_status=excluded.track_status,
    track_status_text=excluded.track_status_text,
    is_accurate=excluded.is_accurate,
    deleted=excluded.deleted
"""

TELEMETRY_SQL = """
INSERT OR IGNORE INTO fastf1_telemetry
    (session_key, driver_number, lap_number, date, rpm, speed, throttle,
     brake, gear, drs, distance, x, y, z, source)
VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
"""

STATS_SQL = """
INSERT INTO fastf1_lap_telemetry_stats
    (session_key, driver_number, lap_number, rpm_mean, rpm_max, rpm_min,
     speed_mean, speed_max, speed_min, throttle_mean, throttle_max,
     brake_mean, brake_max, gear_mean, drs_activations, distance)
VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
ON CONFLICT(session_key, driver_number, lap_number) DO UPDATE SET
    rpm_mean=excluded.rpm_mean,
    rpm_max=excluded.rpm_max,
    rpm_min=excluded.rpm_min,
    speed_mean=excluded.speed_mean,
    speed_max=excluded.speed_max,
    speed_min=excluded.speed_min,
    throttle_mean=excluded.throttle_mean,
    throttle_max=excluded.throttle_max,
    brake_mean=excluded.brake_mean,
    brake_max=excluded.brake_max,
    gear_mean=excluded.gear_mean,
    drs_activations=excluded.drs_activations,
    distance=excluded.distance
"""

STINT_SQL = """
INSERT INTO fastf1_stints
    (session_key, driver_number, stint_number, compound, lap_start, lap_end,
     tyre_age_at_start, tyre_age_at_end, stint_length)
VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
ON CONFLICT(session_key, driver_number, stint_number) DO UPDATE SET
    compound=excluded.compound,
    lap_start=excluded.lap_start,
    lap_end=excluded.lap_end,
    tyre_age_at_start=excluded.tyre_age_at_start,
    tyre_age_at_end=excluded.tyre_age_at_end,
    stint_length=excluded.stint_length
"""


def _executemany(
    con: sqlite3.Connection, sql: str, rows: Sequence[Tuple], chunk: int = 5000
) -> None:
    for start in range(0, len(rows), chunk):
        con.executemany(sql, rows[start : start + chunk])


def save_session_data(
    year: int,
    round_num: int,
    session_name: str,
    data: Dict[str, Any],
    db_path: Optional[Path] = None,
) -> Dict[str, int]:
    """Persist one session atomically and idempotently."""
    if data.get("status") != "success":
        raise ValueError(f"Cannot save unsuccessful session: {data.get('error')}")

    meta = data["meta"]
    key = int(meta["session_key"])
    session_values = tuple(meta.get(column) for column in SESSION_COLUMNS)

    with get_db_connection(db_path) as con:
        try:
            existing = con.execute(
                "SELECT id, session_key FROM fastf1_sessions "
                "WHERE year=? AND round=? AND session_name=?",
                (year, round_num, session_name),
            ).fetchone()

            if existing is not None and int(existing["session_key"]) != key:
                for table in _child_tables():
                    con.execute(
                        f"DELETE FROM {table} WHERE session_key=?",
                        (int(existing["session_key"]),),
                    )
                con.execute(
                    "UPDATE fastf1_sessions SET session_key=? WHERE id=?",
                    (key, existing["id"]),
                )

            if existing is None:
                placeholders = ", ".join("?" for _ in SESSION_COLUMNS)
                con.execute(
                    f"INSERT INTO fastf1_sessions ({', '.join(SESSION_COLUMNS)}) "
                    f"VALUES ({placeholders})",
                    session_values,
                )
            else:
                updates = ", ".join(
                    f"{column}=?" for column in SESSION_COLUMNS
                    if column not in ("year", "round", "session_name")
                )
                values = [
                    meta.get(column)
                    for column in SESSION_COLUMNS
                    if column not in ("year", "round", "session_name")
                ]
                values.append(existing["id"])
                con.execute(
                    f"UPDATE fastf1_sessions SET {updates} WHERE id=?", values
                )

            _executemany(con, LAP_SQL, data["laps_rows"])
            _executemany(con, STATS_SQL, data["stats_rows"])
            _executemany(con, STINT_SQL, data["stints_rows"])
            _executemany(con, TELEMETRY_SQL, data["telemetry_rows"])
            con.commit()
        except Exception:
            con.rollback()
            raise

    return {
        "laps": len(data["laps_rows"]),
        "telemetry": len(data["telemetry_rows"]),
        "stats": len(data["stats_rows"]),
        "stints": len(data["stints_rows"]),
    }


def repair_session_metadata(
    year: int, round_num: int, db_path: Optional[Path] = None
) -> bool:
    try:
        schedule = fastf1.get_event_schedule(year, include_testing=False)
    except Exception as exc:
        print(f"[FAIL] Could not load {year} schedule: {exc}")
        return False

    matches = schedule[schedule["RoundNumber"] == round_num]
    if matches.empty:
        print(f"[FAIL] Round {round_num} not found in {year} schedule")
        return False

    event = matches.iloc[0]
    key = session_key_for(year, round_num)
    date_value = event.get("Session5DateUtc")
    date_start = None
    if date_value is not None:
        try:
            if not pd.isna(date_value):
                date_start = pd.Timestamp(date_value).isoformat()
        except (TypeError, ValueError):
            pass

    with get_db_connection(db_path) as con:
        total_laps = con.execute(
            "SELECT MAX(lap_number) FROM fastf1_laps WHERE session_key=?", (key,)
        ).fetchone()[0]
        con.execute(
            """
            UPDATE fastf1_sessions
            SET event_name=?, official_event_name=?, event_format=?,
                date_start=?, circuit_short_name=?, country_code=?,
                location=?, total_laps=?
            WHERE year=? AND round=? AND session_name='Race'
            """,
            (
                _text(event.get("EventName")),
                _text(event.get("OfficialEventName")),
                _text(event.get("EventFormat")),
                date_start,
                _text(event.get("Location")),
                _text(event.get("Country")),
                _text(event.get("Location")),
                _int(total_laps),
                year,
                round_num,
            ),
        )
        con.commit()
    return True


def repair_all(db_path: Optional[Path] = None) -> int:
    with get_db_connection(db_path) as con:
        sessions = list(
            con.execute(
                "SELECT year, round FROM fastf1_sessions ORDER BY year, round"
            )
        )
    repaired = 0
    for row in sessions:
        if repair_session_metadata(
            int(row["year"]), int(row["round"]), db_path=db_path
        ):
            repaired += 1
    print(f"[OK] Repaired metadata for {repaired}/{len(sessions)} session(s)")
    return repaired


def fetch_year(
    year: int,
    rounds: Optional[List[int]] = None,
    update_only: bool = False,
    force: bool = False,
    max_laps_per_driver: int = 10,
    telemetry_sample_rate: int = 5,
    full_telemetry: bool = False,
    include_telemetry: bool = True,
    db_path: Optional[Path] = None,
) -> Dict[str, int]:
    print(f"\n=== Fetching {year} season ===")
    try:
        events = fastf1.get_event_schedule(year, include_testing=False)
    except Exception as exc:
        print(f"[FAIL] Could not load {year} schedule: {exc}")
        return {"year": year, "ok": 0, "failed": 1, "laps": 0, "telemetry": 0}

    races = events[events["Session5"] == "Race"].copy()
    if rounds:
        races = races[races["RoundNumber"].isin(rounds)]

    print(f"Found {len(races)} races in {year}")
    completed = get_completed_sessions(db_path)
    ok = 0
    failed = 0
    total_laps = 0
    total_telemetry = 0

    for _, event in races.iterrows():
        round_num = int(event["RoundNumber"])
        event_name = str(event.get("EventName", f"Round {round_num}"))
        identity = (year, round_num, "Race")

        if identity in completed and not force:
            if not update_only or session_is_complete(
                year,
                round_num,
                "Race",
                db_path,
                require_telemetry=full_telemetry,
            ):
                print(f"  Round {round_num} ({event_name}): already complete")
                continue

        log_fetch_start(year, round_num, "Race", db_path)
        try:
            data = fetch_session_data(
                year,
                round_num,
                "Race",
                max_laps_per_driver=max_laps_per_driver,
                telemetry_sample_rate=telemetry_sample_rate,
                full_telemetry=full_telemetry,
                include_telemetry=include_telemetry,
            )
            if data.get("status") != "success":
                raise RuntimeError(data.get("error", "unknown fetch error"))

            saved = save_session_data(
                year, round_num, "Race", data, db_path=db_path
            )
            telemetry_points = saved["telemetry"]
            if not include_telemetry:
                with get_db_connection(db_path) as con:
                    telemetry_points = con.execute(
                        "SELECT COUNT(*) FROM fastf1_telemetry "
                        "WHERE session_key=?",
                        (session_key_for(year, round_num),),
                    ).fetchone()[0]
            log_fetch_complete(
                year,
                round_num,
                "Race",
                "completed",
                saved["laps"],
                telemetry_points,
                None,
                db_path,
            )
            ok += 1
            total_laps += saved["laps"]
            total_telemetry += telemetry_points
            warning_count = len(data.get("warnings", []))
            print(
                f"  [OK] Round {round_num} ({event_name}): "
                f"{saved['laps']} laps, {telemetry_points:,} telemetry points, "
                f"{saved['stats']} stats, {saved['stints']} stints"
            )
            if warning_count:
                print(f"    [WARN] {warning_count} telemetry warning(s)")
        except Exception as exc:
            failed += 1
            log_fetch_complete(
                year, round_num, "Race", "failed", 0, 0, str(exc), db_path
            )
            print(f"  [FAIL] Round {round_num} ({event_name}): {exc}")
            time.sleep(1)

    print(
        f"[OK] {year} complete: {ok} fetched, {failed} failed, "
        f"{total_laps} laps, {total_telemetry:,} telemetry points"
    )
    return {
        "year": year,
        "ok": ok,
        "failed": failed,
        "laps": total_laps,
        "telemetry": total_telemetry,
    }


def check_database(db_path: Optional[Path] = None) -> bool:
    path = Path(db_path or DB_PATH)
    print(f"\nDatabase: {path}")
    if not path.is_file():
        print("[FAIL] Database file does not exist")
        return False

    with get_db_connection(db_path) as con:
        integrity = con.execute("PRAGMA integrity_check").fetchone()[0]
        quick = con.execute("PRAGMA quick_check").fetchone()[0]
        foreign = con.execute("PRAGMA foreign_key_check").fetchall()
        print(f"integrity_check: {integrity}")
        print(f"quick_check: {quick}")
        print(f"foreign_key_violations: {len(foreign)}")

        ok = integrity == "ok" and quick == "ok" and not foreign

        for table in (
            "fastf1_sessions",
            "fastf1_laps",
            "fastf1_telemetry",
            "fastf1_stints",
            "fastf1_lap_telemetry_stats",
        ):
            count = con.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
            print(f"{table}: {count:,} rows")

        orphans = {}
        for table in _child_tables():
            orphans[table] = con.execute(
                f"SELECT COUNT(*) FROM {table} c "
                "LEFT JOIN fastf1_sessions s ON s.session_key=c.session_key "
                "WHERE s.session_key IS NULL"
            ).fetchone()[0]
        print(f"orphan_rows: {orphans}")
        if any(orphans.values()):
            ok = False

        running = con.execute(
            "SELECT COUNT(*) FROM fastf1_fetch_log WHERE status='running'"
        ).fetchone()[0]
        print(f"stale_running_logs: {running}")

        if con.execute(
            "SELECT COUNT(*) FROM fastf1_sessions WHERE event_name IS NULL "
            "OR typeof(event_name)='blob' OR event_name='Unknown'"
        ).fetchone()[0]:
            print("[WARN] Some session metadata is missing; run --repair")

        telemetry_nulls = con.execute(
            "SELECT COUNT(*), "
            "SUM(rpm IS NULL), SUM(gear IS NULL), SUM(drs IS NULL), "
            "SUM(x IS NULL), SUM(y IS NULL), SUM(distance IS NULL) "
            "FROM fastf1_telemetry"
        ).fetchone()
        print(f"telemetry_null_summary: {tuple(telemetry_nulls)}")

    print("[OK] Database checks passed" if ok else "[FAIL] Database checks failed")
    return ok


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="FastF1 ingestion (primary telemetry source)"
    )
    parser.add_argument("--year", type=int, default=None)
    parser.add_argument("--round", type=int, default=None)
    parser.add_argument(
        "--rounds",
        type=str,
        default=None,
        help="Comma-separated round numbers, for example 1,2,3,4",
    )
    parser.add_argument("--update", action="store_true")
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--list-only", action="store_true")
    parser.add_argument(
        "--max-laps-per-driver",
        type=int,
        default=10,
        help="Maximum laps per driver; 0 means all laps",
    )
    parser.add_argument(
        "--telemetry-sample-rate",
        type=int,
        default=5,
        help="Keep every Nth lap for aggregated telemetry stats",
    )
    parser.add_argument("--full-telemetry", action="store_true")
    parser.add_argument(
        "--laps-only",
        action="store_true",
        help="Store lap/stint data without downloading high-frequency telemetry",
    )
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--repair", action="store_true")
    parser.add_argument("--db", type=Path, default=None)
    parser.add_argument("--cache-dir", type=Path, default=None)
    parser.add_argument(
        "--stale-hours", type=float, default=DEFAULT_STALE_HOURS
    )
    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    global DB_PATH, CACHE_DIR

    args = build_parser().parse_args(argv)
    if args.db is not None:
        DB_PATH = args.db.resolve()
    if args.cache_dir is not None:
        CACHE_DIR = args.cache_dir.resolve()
        _configure_cache(CACHE_DIR)

    init_fastf1_tables()
    recovered = recover_stale_running(args.stale_hours)
    if recovered:
        print(f"[OK] Recovered {recovered} stale running log(s)")

    if args.check:
        return 0 if check_database() else 1

    if args.repair:
        repair_all()
        return 0 if check_database() else 1

    if args.list_only:
        years = [args.year] if args.year else list(range(2022, 2027))
        for year in years:
            try:
                events = fastf1.get_event_schedule(
                    year, include_testing=False
                )
            except Exception as exc:
                print(f"[FAIL] {year}: {exc}")
                continue
            races = events[events["Session5"] == "Race"]
            print(f"\n{year} Season ({len(races)} races):")
            for _, event in races.iterrows():
                print(
                    f"  Round {int(event['RoundNumber'])}: "
                    f"{event['EventName']}"
                )
        return 0

    years = [args.year] if args.year else list(range(2022, 2027))
    if args.rounds:
        rounds = [
            int(value.strip())
            for value in args.rounds.split(",")
            if value.strip()
        ]
    else:
        rounds = [args.round] if args.round else None
    results = [
        fetch_year(
            year,
            rounds=rounds,
            update_only=args.update,
            force=args.force,
            max_laps_per_driver=max(args.max_laps_per_driver, 0),
            telemetry_sample_rate=max(args.telemetry_sample_rate, 1),
            full_telemetry=args.full_telemetry,
            include_telemetry=not args.laps_only,
        )
        for year in years
    ]

    failures = sum(result["failed"] for result in results)
    fetched = sum(result["ok"] for result in results)
    print(
        f"\n[OK] Ingestion finished: {fetched} session(s) fetched, "
        f"{failures} failed"
    )
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
