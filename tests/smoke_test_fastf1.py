#!/usr/bin/env python
"""Isolated end-to-end smoke test for the FastF1 pipeline.

The test never touches tyre.db. It creates a temporary database, validates
synthetic rows, then fetches one cached real session and checks idempotency.
"""
from __future__ import annotations

import sqlite3
import sys
import tempfile
from pathlib import Path
from typing import Any, Dict

import pandas as pd

from f1_strategy.ingestion import fetch_fastf1 as pipeline


def _synthetic_data() -> Dict[str, Any]:
    key = pipeline.session_key_for(2024, 99)
    laps = pd.DataFrame(
        {
            "DriverNumber": [1, 1, 1, 2, 2],
            "LapNumber": [1, 2, 3, 1, 2],
            "LapTime": [
                pd.Timedelta(seconds=95.1),
                pd.Timedelta(seconds=94.8),
                pd.Timedelta(seconds=94.6),
                pd.Timedelta(seconds=96.0),
                pd.Timedelta(seconds=95.5),
            ],
            "Sector1Time": [pd.Timedelta(seconds=30.1)] * 5,
            "Sector2Time": [pd.Timedelta(seconds=33.0)] * 5,
            "Sector3Time": [pd.Timedelta(seconds=32.0)] * 5,
            "Sector1SessionTime": [pd.Timedelta(seconds=100.0)] * 5,
            "Sector2SessionTime": [pd.Timedelta(seconds=133.0)] * 5,
            "Sector3SessionTime": [pd.Timedelta(seconds=165.0)] * 5,
            "SpeedST": [301.0, 302.0, 303.0, 299.0, 300.0],
            "Compound": ["MEDIUM", "MEDIUM", "HARD", "SOFT", "SOFT"],
            "TyreLife": [1, 2, 1, 1, 2],
            "FreshTyre": [True, False, True, True, False],
            "Team": ["Team A"] * 3 + ["Team B"] * 2,
            "Driver": ["Driver A"] * 3 + ["Driver B"] * 2,
            "Stint": [1, 1, 2, 1, 1],
            "PitOutTime": [
                pd.Timedelta(seconds=0),
                pd.NaT,
                pd.Timedelta(seconds=0),
                pd.Timedelta(seconds=0),
                pd.NaT,
            ],
            "TrackStatus": ["1", "12", "1", "1", "12"],
            "IsAccurate": [True] * 5,
            "Deleted": [False] * 5,
        }
    )
    prepared = pipeline._prepare_laps(laps)
    lap_rows = pipeline._build_lap_rows(prepared, key)
    stint_rows = pipeline._build_stints(prepared, key)
    telemetry_rows = [
        (key, 1, 1, 1000.0, 12000.0, 300.0, 100.0, 0.0, 8, 0, 1000.0, 1.0, 2.0, 3.0, "fastf1"),
        (key, 1, 1, 1000.1, 12100.0, 301.0, 100.0, 0.0, 8, 0, 1001.0, 1.1, 2.1, 3.1, "fastf1"),
    ]
    stats_rows = [
        (key, 1, 1, 12050.0, 12100.0, 12000.0, 300.5, 301.0, 300.0,
         100.0, 100.0, 0.0, 0.0, 8.0, 0, 1001.0)
    ]
    meta = {
        "year": 2024,
        "round": 99,
        "event_name": "Synthetic Grand Prix",
        "official_event_name": "Synthetic Grand Prix",
        "event_format": "conventional",
        "session_name": "Race",
        "session_key": key,
        "date_start": "2024-01-01T00:00:00",
        "circuit_key": None,
        "circuit_short_name": "Test Circuit",
        "country_code": "Testland",
        "location": "Test City",
        "total_laps": 3,
        "scheduled_distance": None,
    }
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
        "missing_telemetry": 0,
        "warnings": [],
    }


def _counts(con: sqlite3.Connection, key: int) -> Dict[str, int]:
    return {
        "laps": con.execute(
            "SELECT COUNT(*) FROM fastf1_laps WHERE session_key=?", (key,)
        ).fetchone()[0],
        "telemetry": con.execute(
            "SELECT COUNT(*) FROM fastf1_telemetry WHERE session_key=?", (key,)
        ).fetchone()[0],
        "stats": con.execute(
            "SELECT COUNT(*) FROM fastf1_lap_telemetry_stats WHERE session_key=?",
            (key,),
        ).fetchone()[0],
        "stints": con.execute(
            "SELECT COUNT(*) FROM fastf1_stints WHERE session_key=?", (key,)
        ).fetchone()[0],
    }


def _assert(condition: bool, message: str) -> None:
    if not condition:
        raise AssertionError(message)


def run_smoke_test() -> None:
    with tempfile.TemporaryDirectory(prefix="f1_smoke_") as temp_dir:
        db_path = Path(temp_dir) / "smoke.db"
        pipeline.DB_PATH = db_path
        pipeline.init_fastf1_tables()

        # 1. Synthetic save: mappings, derived fields, and idempotency.
        synthetic = _synthetic_data()
        first = pipeline.save_session_data(2024, 99, "Race", synthetic)
        second = pipeline.save_session_data(2024, 99, "Race", synthetic)
        _assert(first == second, "Synthetic save is not idempotent")

        key = pipeline.session_key_for(2024, 99)
        with pipeline.get_db_connection() as con:
            counts = _counts(con, key)
            _assert(counts == {"laps": 5, "telemetry": 2, "stats": 1, "stints": 3},
                    f"Unexpected synthetic counts: {counts}")
            row = con.execute(
                "SELECT event_name, country_code, location, total_laps "
                "FROM fastf1_sessions WHERE session_key=?", (key,)
            ).fetchone()
            _assert(row["event_name"] == "Synthetic Grand Prix", "event_name mapping failed")
            _assert(row["country_code"] == "Testland", "country mapping failed")
            _assert(row["location"] == "Test City", "location mapping failed")
            _assert(row["total_laps"] == 3, "total_laps mapping failed")

            lap = con.execute(
                "SELECT speed_trap_speed, tyre_age_at_start, is_pit_out_lap, "
                "track_status_text FROM fastf1_laps "
                "WHERE session_key=? AND driver_number=1 AND lap_number=1",
                (key,),
            ).fetchone()
            _assert(lap["speed_trap_speed"] == 301.0, "speed trap mapping failed")
            _assert(lap["tyre_age_at_start"] == 1, "tyre age derivation failed")
            _assert(lap["is_pit_out_lap"] == 1, "pit-out derivation failed")
            _assert(lap["track_status_text"] == "1", "track status text lost")

        # 2. Real cached session: end-to-end fetch and second-save idempotency.
        real = pipeline.fetch_session_data(
            2024, 1, "Race", max_laps_per_driver=1,
            telemetry_sample_rate=1, full_telemetry=True,
        )
        _assert(real["status"] == "success", f"Real fetch failed: {real.get('error')}")
        _assert(real["laps_count"] > 0, "Real session has no laps")
        _assert(real["telemetry_points"] > 0, "Real session has no telemetry")
        _assert(real["stats_count"] > 0, "Real session has no telemetry stats")
        _assert(real["stints_count"] > 0, "Real session has no stints")

        real_first = pipeline.save_session_data(2024, 1, "Race", real)
        real_second = pipeline.save_session_data(2024, 1, "Race", real)
        _assert(real_first == real_second, "Real save is not idempotent")
        real_key = pipeline.session_key_for(2024, 1)

        with pipeline.get_db_connection() as con:
            session = con.execute(
                "SELECT event_name, country_code, location, total_laps "
                "FROM fastf1_sessions WHERE session_key=?", (real_key,)
            ).fetchone()
            _assert(session["event_name"] == "Bahrain Grand Prix",
                    f"Wrong event name: {session['event_name']}")
            _assert(session["country_code"] == "Bahrain",
                    f"Wrong country: {session['country_code']}")
            _assert(session["location"] == "Sakhir",
                    f"Wrong location: {session['location']}")
            _assert(session["total_laps"] == 57,
                    f"Wrong total laps: {session['total_laps']}")

            speed_traps = con.execute(
                "SELECT COUNT(*) FROM fastf1_laps "
                "WHERE session_key=? AND speed_trap_speed IS NOT NULL", (real_key,)
            ).fetchone()[0]
            tyre_ages = con.execute(
                "SELECT COUNT(*) FROM fastf1_laps "
                "WHERE session_key=? AND tyre_age_at_start IS NOT NULL", (real_key,)
            ).fetchone()[0]
            pit_outs = con.execute(
                "SELECT COUNT(*) FROM fastf1_laps "
                "WHERE session_key=? AND is_pit_out_lap=1", (real_key,)
            ).fetchone()[0]
            _assert(speed_traps > 0, "No speed trap values")
            _assert(tyre_ages > 0, "No tyre age values")
            _assert(pit_outs > 0, "No pit-out laps")

            nulls = con.execute(
                "SELECT SUM(rpm IS NULL), SUM(speed IS NULL), "
                "SUM(gear IS NULL), SUM(drs IS NULL), SUM(x IS NULL), "
                "SUM(y IS NULL), SUM(distance IS NULL) "
                "FROM fastf1_telemetry WHERE session_key=?", (real_key,)
            ).fetchone()
            _assert(all(value == 0 for value in nulls),
                    f"Telemetry contains nulls: {tuple(nulls)}")

        # 3. Stale running log recovery.
        with pipeline.get_db_connection() as con:
            con.execute(
                "INSERT INTO fastf1_fetch_log "
                "(year, round, session_name, status, started_at) "
                "VALUES (2024, 98, 'Race', 'running', datetime('now', '-10 hours'))"
            )
            con.commit()
        recovered = pipeline.recover_stale_running(6)
        _assert(recovered >= 1, "Stale running log was not recovered")
        with pipeline.get_db_connection() as con:
            status = con.execute(
                "SELECT status FROM fastf1_fetch_log "
                "WHERE year=2024 AND round=98 AND session_name='Race'"
            ).fetchone()[0]
            _assert(status == "failed", f"Stale log status is {status}")

        # 4. Database integrity and orphan checks.
        _assert(pipeline.check_database(), "Database integrity check failed")

    print("\nSMOKE TEST PASSED")


if __name__ == "__main__":
    try:
        run_smoke_test()
    except Exception as exc:
        print(f"\nSMOKE TEST FAILED: {type(exc).__name__}: {exc}")
        raise
