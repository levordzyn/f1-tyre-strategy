#!/usr/bin/env python
"""
Phase 1 Full Fetch: Fetch all completed races (2023-2026) from OpenF1 into data/tyre.db.
Idempotent: re-running adds nothing. Logs missing data.
"""
import os
import json
import time
import sqlite3
import requests
import pandas as pd
import numpy as np
from datetime import datetime
from typing import Optional, List, Dict, Any

from f1_strategy.paths import DB_PATH, LOG_DIR, OPENF1_CACHE_DIR as CACHE_DIR

BASE = "https://api.openf1.org/v1"
CACHE_DIR.mkdir(parents=True, exist_ok=True)
LOG_DIR.mkdir(parents=True, exist_ok=True)

# ─── HTTP with caching & rate-limit handling ───
def fetch(endpoint: str, params: Optional[dict] = None) -> List[dict]:
    url = f"{BASE}/{endpoint}"
    cache_key = f"{endpoint.replace('/', '_')}"
    if params:
        cache_key += "_" + json.dumps(params, sort_keys=True)
    cache_key = cache_key.replace(":", "_").replace("{", "").replace("}", "").replace('"', '').replace(" ", "_")[:200]
    cache_file = CACHE_DIR / f"{cache_key}.json"
    
    if cache_file.exists():
        with open(cache_file) as f:
            return json.load(f)
    
    for attempt in range(5):
        r = requests.get(url, params=params, timeout=60)
        if r.status_code == 429:
            wait = 2 ** attempt
            print(f"  [429] Rate limited, waiting {wait}s...")
            time.sleep(wait)
            continue
        if r.status_code == 404:
            # No data for this endpoint/session - not an error
            data = []
            with open(cache_file, "w") as f:
                json.dump(data, f)
            return data
        r.raise_for_status()
        data = r.json()
        with open(cache_file, "w") as f:
            json.dump(data, f)
        return data
    raise RuntimeError(f"Too many 429s for {endpoint}")

# ─── Database setup ───
SCHEMA = """
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS fetch_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    endpoint TEXT NOT NULL,
    params TEXT NOT NULL,
    rows_fetched INTEGER NOT NULL,
    fetched_at TEXT NOT NULL DEFAULT (datetime('now')),
    status TEXT NOT NULL,  -- 'ok', 'empty', 'error'
    error_msg TEXT
);

CREATE TABLE IF NOT EXISTS meetings (
    meeting_key INTEGER PRIMARY KEY,
    meeting_name TEXT,
    meeting_official_name TEXT,
    location TEXT,
    country_code TEXT,
    circuit_key INTEGER,
    circuit_short_name TEXT,
    date_start TEXT,
    date_end TEXT,
    year INTEGER,
    is_cancelled INTEGER
);

CREATE TABLE IF NOT EXISTS sessions (
    session_key INTEGER PRIMARY KEY,
    meeting_key INTEGER REFERENCES meetings(meeting_key),
    session_type TEXT,
    session_name TEXT,
    date_start TEXT,
    date_end TEXT,
    circuit_key INTEGER,
    circuit_short_name TEXT,
    year INTEGER,
    is_cancelled INTEGER
);

CREATE TABLE IF NOT EXISTS drivers (
    driver_number INTEGER,
    session_key INTEGER REFERENCES sessions(session_key),
    meeting_key INTEGER,
    broadcast_name TEXT,
    full_name TEXT,
    name_acronym TEXT,
    team_name TEXT,
    team_colour TEXT,
    first_name TEXT,
    last_name TEXT,
    country_code TEXT,
    PRIMARY KEY (driver_number, session_key)
);

CREATE TABLE IF NOT EXISTS laps (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_key INTEGER REFERENCES sessions(session_key),
    meeting_key INTEGER,
    driver_number INTEGER,
    lap_number INTEGER,
    date_start TEXT,
    lap_duration REAL,
    duration_sector_1 REAL,
    duration_sector_2 REAL,
    duration_sector_3 REAL,
    i1_speed REAL,
    i2_speed REAL,
    st_speed REAL,
    is_pit_out_lap INTEGER,
    segments_sector_1 TEXT,  -- JSON array
    segments_sector_2 TEXT,
    segments_sector_3 TEXT,
    UNIQUE(session_key, driver_number, lap_number)
);

CREATE TABLE IF NOT EXISTS stints (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_key INTEGER REFERENCES sessions(session_key),
    meeting_key INTEGER,
    driver_number INTEGER,
    stint_number INTEGER,
    lap_start INTEGER,
    lap_end INTEGER,
    compound TEXT,
    tyre_age_at_start INTEGER,
    UNIQUE(session_key, driver_number, stint_number)
);

CREATE TABLE IF NOT EXISTS pit_stops (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_key INTEGER REFERENCES sessions(session_key),
    meeting_key INTEGER,
    driver_number INTEGER,
    lap_number INTEGER,
    date TEXT,
    stop_duration REAL,
    lane_duration REAL,
    pit_duration REAL,
    UNIQUE(session_key, driver_number, lap_number)
);

CREATE TABLE IF NOT EXISTS race_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_key INTEGER REFERENCES sessions(session_key),
    meeting_key INTEGER,
    date TEXT,
    driver_number INTEGER,
    lap_number INTEGER,
    category TEXT,
    flag TEXT,
    scope TEXT,
    sector INTEGER,
    qualifying_phase INTEGER,
    message TEXT
);

CREATE TABLE IF NOT EXISTS weather (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_key INTEGER REFERENCES sessions(session_key),
    meeting_key INTEGER,
    date TEXT,
    track_temperature REAL,
    air_temperature REAL,
    humidity REAL,
    pressure REAL,
    wind_speed REAL,
    wind_direction REAL,
    rainfall REAL,
    UNIQUE(session_key, date)
);

CREATE TABLE IF NOT EXISTS intervals (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_key INTEGER REFERENCES sessions(session_key),
    meeting_key INTEGER,
    date TEXT,
    driver_number INTEGER,
    interval REAL,
    gap_to_leader REAL,
    UNIQUE(session_key, driver_number, date)
);

CREATE TABLE IF NOT EXISTS positions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_key INTEGER REFERENCES sessions(session_key),
    meeting_key INTEGER,
    date TEXT,
    driver_number INTEGER,
    position INTEGER,
    UNIQUE(session_key, driver_number, date)
);

CREATE INDEX IF NOT EXISTS idx_laps_session_driver ON laps(session_key, driver_number);
CREATE INDEX IF NOT EXISTS idx_stints_session_driver ON stints(session_key, driver_number);
CREATE INDEX IF NOT EXISTS idx_pit_session_driver ON pit_stops(session_key, driver_number);
CREATE INDEX IF NOT EXISTS idx_weather_session ON weather(session_key);
CREATE INDEX IF NOT EXISTS idx_intervals_session ON intervals(session_key);
"""

def init_db():
    with sqlite3.connect(DB_PATH) as con:
        con.executescript(SCHEMA)
    print(f"Database initialized: {DB_PATH}")

def log_fetch(endpoint: str, params: dict, rows: int, status: str, error: str = None):
    with sqlite3.connect(DB_PATH) as con:
        con.execute("""
            INSERT INTO fetch_log (endpoint, params, rows_fetched, status, error_msg)
            VALUES (?, ?, ?, ?, ?)
        """, (endpoint, json.dumps(params), rows, status, error))

# ─── Inserters (idempotent via UNIQUE constraints) ───
def insert_meetings(rows: List[dict]) -> int:
    with sqlite3.connect(DB_PATH) as con:
        cur = con.executemany("""
            INSERT OR IGNORE INTO meetings
            (meeting_key, meeting_name, meeting_official_name, location, country_code,
             circuit_key, circuit_short_name, date_start, date_end, year, is_cancelled)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, [(r["meeting_key"], r.get("meeting_name"), r.get("meeting_official_name"),
               r.get("location"), r.get("country_code"), r.get("circuit_key"),
               r.get("circuit_short_name"), r.get("date_start"), r.get("date_end"),
               r.get("year"), int(r.get("is_cancelled", False))) for r in rows])
        return cur.rowcount

def insert_sessions(rows: List[dict]) -> int:
    with sqlite3.connect(DB_PATH) as con:
        cur = con.executemany("""
            INSERT OR IGNORE INTO sessions
            (session_key, meeting_key, session_type, session_name, date_start, date_end,
             circuit_key, circuit_short_name, year, is_cancelled)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, [(r["session_key"], r["meeting_key"], r.get("session_type"), r.get("session_name"),
               r.get("date_start"), r.get("date_end"), r.get("circuit_key"),
               r.get("circuit_short_name"), r.get("year"), int(r.get("is_cancelled", False))) for r in rows])
        return cur.rowcount

def insert_drivers(rows: List[dict], session_key: int) -> int:
    with sqlite3.connect(DB_PATH) as con:
        cur = con.executemany("""
            INSERT OR IGNORE INTO drivers
            (driver_number, session_key, meeting_key, broadcast_name, full_name,
             name_acronym, team_name, team_colour, first_name, last_name, country_code)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, [(r["driver_number"], session_key, r.get("meeting_key"),
               r.get("broadcast_name"), r.get("full_name"), r.get("name_acronym"),
               r.get("team_name"), r.get("team_colour"), r.get("first_name"),
               r.get("last_name"), r.get("country_code")) for r in rows])
        return cur.rowcount

def insert_laps(rows: List[dict], session_key: int, meeting_key: int) -> int:
    with sqlite3.connect(DB_PATH) as con:
        cur = con.executemany("""
            INSERT OR IGNORE INTO laps
            (session_key, meeting_key, driver_number, lap_number, date_start,
             lap_duration, duration_sector_1, duration_sector_2, duration_sector_3,
             i1_speed, i2_speed, st_speed, is_pit_out_lap,
             segments_sector_1, segments_sector_2, segments_sector_3)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, [(session_key, meeting_key, r["driver_number"], r["lap_number"],
               r.get("date_start"), r.get("lap_duration"),
               r.get("duration_sector_1"), r.get("duration_sector_2"), r.get("duration_sector_3"),
               r.get("i1_speed"), r.get("i2_speed"), r.get("st_speed"),
               int(r.get("is_pit_out_lap", False)),
               json.dumps(r.get("segments_sector_1")) if r.get("segments_sector_1") else None,
               json.dumps(r.get("segments_sector_2")) if r.get("segments_sector_2") else None,
               json.dumps(r.get("segments_sector_3")) if r.get("segments_sector_3") else None) for r in rows])
        return cur.rowcount

def insert_stints(rows: List[dict], session_key: int, meeting_key: int) -> int:
    with sqlite3.connect(DB_PATH) as con:
        cur = con.executemany("""
            INSERT OR IGNORE INTO stints
            (session_key, meeting_key, driver_number, stint_number, lap_start,
             lap_end, compound, tyre_age_at_start)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """, [(session_key, meeting_key, r["driver_number"], r["stint_number"],
               r["lap_start"], r["lap_end"], r["compound"], r["tyre_age_at_start"]) for r in rows])
        return cur.rowcount

def reconcile_stint_laps(session_key: int, meeting_key: int) -> Dict[str, int]:
    """
    Verify and fix stint-lap alignment after inserting stints and laps.
    Returns dict with reconciliation stats.
    Uses direct SQL queries to avoid stale data from pd.read_sql caching.
    """
    stats = {'checked': 0, 'aligned': 0, 'fixed': 0, 'errors': 0}
    
    with sqlite3.connect(DB_PATH) as con:
        con.row_factory = sqlite3.Row
        cur = con.cursor()
        
        # Get actual lap range per driver from laps table (use direct SQL for freshness)
        cur.execute("""
            SELECT driver_number, MIN(lap_number) as min_lap, MAX(lap_number) as max_lap, COUNT(*) as cnt
            FROM laps WHERE session_key = ?
            GROUP BY driver_number
        """, (session_key,))
        actual_laps_rows = cur.fetchall()
        
        if not actual_laps_rows:
            return {'checked': 0, 'aligned': 0, 'fixed': 0, 'errors': 0}
        
        max_lap = max(row['max_lap'] for row in actual_laps_rows)
        
        # Check alignment and fix if needed
        for driver_laps in actual_laps_rows:
            stats['checked'] += 1
            driver = driver_laps['driver_number']
            min_lap = driver_laps['min_lap']
            max_lap_driver = driver_laps['max_lap']
            
            # Get stints for this driver using direct SQL (fresh read)
            cur.execute("""
                SELECT stint_number, compound, lap_start, lap_end, tyre_age_at_start
                FROM stints WHERE session_key = ? AND driver_number = ?
                ORDER BY stint_number
            """, (session_key, driver))
            driver_stints_rows = cur.fetchall()
            
            if not driver_stints_rows:
                stats['errors'] += 1
                print(f"  ⚠️ Session {session_key}, Driver {driver}: No stints found but has laps")
                continue
            
            # Create DataFrame with explicit column names
            driver_stints = pd.DataFrame(driver_stints_rows, 
                columns=['stint_number', 'compound', 'lap_start', 'lap_end', 'tyre_age_at_start'])
            
            # Check if stint boundaries cover all laps
            stint_min = driver_stints['lap_start'].min()
            stint_max = driver_stints['lap_end'].max()
            min_lap = driver_laps['min_lap']
            max_lap_driver = driver_laps['max_lap']
            
            needs_fix = False
            fix_actions = []
            
            # Check if first stint starts before first lap
            if stint_min > min_lap:
                needs_fix = True
                fix_actions.append(f"first stint starts at {stint_min} but first lap is {min_lap}")
            
            # Check if last stint ends after last lap
            if stint_max < max_lap_driver:
                needs_fix = True
                fix_actions.append(f"last stint ends at {stint_max} but last lap is {max_lap_driver}")
            
            # Check for gaps between stints
            driver_stints_sorted = driver_stints.sort_values('stint_number')
            for i in range(len(driver_stints) - 1):
                curr_end = driver_stints.iloc[i]['lap_end']
                next_start = driver_stints.iloc[i+1]['lap_start']
                if next_start > curr_end + 1:
                    needs_fix = True
                    fix_actions.append(f"gap between stint {driver_stints.iloc[i]['stint_number']} end ({curr_end}) and stint {driver_stints.iloc[i+1]['stint_number']} start ({next_start})")
            
            if needs_fix:
                stats['fixed'] += 1
                print(f"  🔧 Session {session_key}, Driver {driver}: Stint-lap misalignment - {'; '.join(fix_actions)}")
                
                # Fix using the SAME connection
                # Fix first stint
                if stint_min > min_lap:
                    stint_num = int(driver_stints.iloc[0]['stint_number'])
                    result = con.execute("""
                        UPDATE stints SET lap_start = ? 
                        WHERE session_key = ? AND driver_number = ? AND stint_number = ?
                    """, (min_lap, session_key, driver, stint_num))
                    print(f"    Fix first stint {stint_num}: rowcount={result.rowcount}")
                
                # Fix last stint
                if stint_max < max_lap_driver:
                    stint_num = int(driver_stints.iloc[-1]['stint_number'])
                    result = cur.execute("""
                        UPDATE stints SET lap_end = ? 
                        WHERE session_key = ? AND driver_number = ? AND stint_number = ?
                    """, (max_lap_driver, session_key, driver, stint_num))
                    print(f"    Fix last stint {stint_num}: rowcount={result.rowcount}")
                
                # Fix gaps by extending previous stint to next_start - 1
                driver_stints_sorted = driver_stints.sort_values('stint_number')
                for i in range(len(driver_stints) - 1):
                    curr = driver_stints.iloc[i]
                    next_stint = driver_stints.iloc[i+1]
                    if next_stint['lap_start'] > curr['lap_end'] + 1:
                        new_end = int(next_stint['lap_start']) - 1
                        stint_num = int(curr['stint_number'])
                        result = con.execute("""
                            UPDATE stints SET lap_end = ? 
                            WHERE session_key = ? AND driver_number = ? AND stint_number = ?
                        """, (new_end, session_key, driver, stint_num))
                        print(f"    Fix gap stint {stint_num}: rowcount={result.rowcount}")
                
                con.commit()
                stats['fixed'] += 1
            else:
                stats['aligned'] += 1
        
        return {'checked': stats['checked'], 'aligned': stats['aligned'], 'fixed': stats['fixed'], 'errors': stats['errors']}
def insert_pit_stops(rows: List[dict], session_key: int, meeting_key: int) -> int:
    with sqlite3.connect(DB_PATH) as con:
        cur = con.executemany("""
            INSERT OR IGNORE INTO pit_stops
            (session_key, meeting_key, driver_number, lap_number, date,
             stop_duration, lane_duration, pit_duration)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """, [(session_key, meeting_key, r["driver_number"], r["lap_number"],
               r.get("date"), r.get("stop_duration"), r.get("lane_duration"), r.get("pit_duration")) for r in rows])
        return cur.rowcount

def insert_race_events(rows: List[dict], session_key: int, meeting_key: int) -> int:
    with sqlite3.connect(DB_PATH) as con:
        cur = con.executemany("""
            INSERT OR IGNORE INTO race_events
            (session_key, meeting_key, date, driver_number, lap_number,
             category, flag, scope, sector, qualifying_phase, message)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, [(session_key, meeting_key, r.get("date"), r.get("driver_number"),
               r.get("lap_number"), r.get("category"), r.get("flag"), r.get("scope"),
               r.get("sector"), r.get("qualifying_phase"), r.get("message")) for r in rows])
        return cur.rowcount

def insert_weather(rows: List[dict], session_key: int, meeting_key: int) -> int:
    with sqlite3.connect(DB_PATH) as con:
        cur = con.executemany("""
            INSERT OR IGNORE INTO weather
            (session_key, meeting_key, date, track_temperature, air_temperature,
             humidity, pressure, wind_speed, wind_direction, rainfall)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, [(session_key, meeting_key, r.get("date"), r.get("track_temperature"),
               r.get("air_temperature"), r.get("humidity"), r.get("pressure"),
               r.get("wind_speed"), r.get("wind_direction"), r.get("rainfall")) for r in rows])
        return cur.rowcount

def insert_intervals(rows: List[dict], session_key: int, meeting_key: int) -> int:
    with sqlite3.connect(DB_PATH) as con:
        cur = con.executemany("""
            INSERT OR IGNORE INTO intervals
            (session_key, meeting_key, date, driver_number, interval, gap_to_leader)
            VALUES (?, ?, ?, ?, ?, ?)
        """, [(session_key, meeting_key, r.get("date"), r.get("driver_number"),
               r.get("interval"), r.get("gap_to_leader")) for r in rows])
        return cur.rowcount

def insert_positions(rows: List[dict], session_key: int, meeting_key: int) -> int:
    with sqlite3.connect(DB_PATH) as con:
        cur = con.executemany("""
            INSERT OR IGNORE INTO positions
            (session_key, meeting_key, date, driver_number, position)
            VALUES (?, ?, ?, ?, ?)
        """, [(session_key, meeting_key, r.get("date"), r.get("driver_number"),
               r.get("position")) for r in rows])
        return cur.rowcount

# ─── Main fetch loop ───
def fetch_all_races(years: List[int] = [2023, 2024, 2025, 2026]):
    init_db()
    
    for year in years:
        print(f"\n{'='*60}")
        print(f"YEAR {year}")
        print(f"{'='*60}")
        
        # 1. Meetings
        meetings = fetch("meetings", {"year": year})
        log_fetch("meetings", {"year": year}, len(meetings), "ok" if meetings else "empty")
        n_meetings = insert_meetings(meetings)
        print(f"Meetings: {len(meetings)} fetched, {n_meetings} new")
        
        # 2. For each meeting, get Race sessions
        for meeting in meetings:
            meeting_key = meeting["meeting_key"]
            circuit = meeting.get("circuit_short_name", "Unknown")
            
            sessions = fetch("sessions", {"meeting_key": meeting_key})
            log_fetch("sessions", {"meeting_key": meeting_key}, len(sessions), "ok" if sessions else "empty")
            insert_sessions(sessions)
            
            # Filter to Race sessions only (including Sprint)
            race_sessions = [s for s in sessions if s.get("session_name") in ("Race", "Sprint")]
            
            for session in race_sessions:
                session_key = session["session_key"]
                session_name = session.get("session_name", "Race")
                print(f"\n  → {circuit} {year} {session_name} (session_key={session_key})")
                
                # Use separate connections for each phase to avoid locking
                # Phase 1: Insert core data (drivers, laps, stints)
                with sqlite3.connect(DB_PATH) as con:
                    # Drivers
                    drivers = fetch("drivers", {"session_key": session_key})
                    log_fetch("drivers", {"session_key": session_key}, len(drivers), "ok" if drivers else "empty")
                    n_drivers = insert_drivers(drivers, session_key)
                    print(f"    Drivers: {len(drivers)} fetched, {n_drivers} new")
                    
                    # Laps
                    laps = fetch("laps", {"session_key": session_key})
                    log_fetch("laps", {"session_key": session_key}, len(laps), "ok" if laps else "empty")
                    n_laps = insert_laps(laps, session_key, meeting_key)
                    print(f"    Laps: {len(laps)} fetched, {n_laps} new")
                    
                    # Stints
                    stints = fetch("stints", {"session_key": session_key})
                    log_fetch("stints", {"session_key": session_key}, len(stints), "ok" if stints else "empty")
                    n_stints = insert_stints(stints, session_key, meeting_key)
                    print(f"    Stints: {len(stints)} fetched, {n_stints} new")
                
                # Phase 2: Reconcile stint-lap alignment (separate connection)
                if stints:
                    recon_stats = reconcile_stint_laps(session_key, meeting_key)
                    print(f"    Reconciliation: {recon_stats['aligned']} aligned, {recon_stats['fixed']} fixed, {recon_stats['errors']} errors")
                
                # Phase 3: Insert remaining data (new connection)
                with sqlite3.connect(DB_PATH) as con:
                    # Pit stops
                    pits = fetch("pit", {"session_key": session_key})
                    log_fetch("pit", {"session_key": session_key}, len(pits), "ok" if pits else "empty")
                    n_pits = insert_pit_stops(pits, session_key, meeting_key)
                    print(f"    Pit stops: {len(pits)} fetched, {n_pits} new")
                    
                    # Race control
                    events = fetch("race_control", {"session_key": session_key})
                    log_fetch("race_control", {"session_key": session_key}, len(events), "ok" if events else "empty")
                    n_events = insert_race_events(events, session_key, meeting_key)
                    print(f"    Race events: {len(events)} fetched, {n_events} new")
                    
                    # Weather
                    weather = fetch("weather", {"session_key": session_key})
                    log_fetch("weather", {"session_key": session_key}, len(weather), "ok" if weather else "empty")
                    n_weather = insert_weather(weather, session_key, meeting_key)
                    print(f"    Weather: {len(weather)} fetched, {n_weather} new")
                    
                    # Intervals (can be large)
                    intervals = fetch("intervals", {"session_key": session_key})
                    log_fetch("intervals", {"session_key": session_key}, len(intervals), "ok" if intervals else "empty")
                    n_intervals = insert_intervals(intervals, session_key, meeting_key)
                    print(f"    Intervals: {len(intervals)} fetched, {n_intervals} new")
                    
                    # Positions
                    positions = fetch("position", {"session_key": session_key})
                    log_fetch("position", {"session_key": session_key}, len(positions), "ok" if positions else "empty")
                    n_pos = insert_positions(positions, session_key, meeting_key)
                    print(f"    Positions: {len(positions)} fetched, {n_pos} new")
                print(f"    Positions: {len(positions)} fetched, {n_pos} new")
    
    print(f"\n{'='*60}")
    print("FETCH COMPLETE")
    print(f"{'='*60}")
    
    # Summary
    with sqlite3.connect(DB_PATH) as con:
        tables = ["meetings", "sessions", "drivers", "laps", "stints", "pit_stops", 
                  "race_events", "weather", "intervals", "positions"]
        for t in tables:
            cnt = con.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
            print(f"  {t}: {cnt:,} rows")
        
        # Fetch log summary
        log_summary = con.execute("""
            SELECT endpoint, status, COUNT(*) as calls, SUM(rows_fetched) as total_rows
            FROM fetch_log
            GROUP BY endpoint, status
        """).fetchall()
        print("\nFetch log summary:")
        for row in log_summary:
            print(f"  {row[0]}: {row[1]} - {row[2]} calls, {row[3]:,} rows")

if __name__ == "__main__":
    fetch_all_races([2023, 2024, 2025, 2026])