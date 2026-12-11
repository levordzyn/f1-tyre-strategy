#!/usr/bin/env python
"""
Fetch data from f1.db (read-only) into tyre.db for completed races.
Tables: sessions, results, qualifying, practice, sprint, sprint_qualifying, weather, race_status
"""
import sqlite3

from f1_strategy.paths import DB_PATH as TYRE_DB, F1_DB_PATH as F1_DB

def main():
    # Connect to f1.db read-only
    f1_con = sqlite3.connect(f"file:{F1_DB}?mode=ro", uri=True)
    f1_con.execute("PRAGMA query_only = ON")
    f1_cur = f1_con.cursor()

    # Connect to tyre.db (writable)
    tyre_con = sqlite3.connect(TYRE_DB)
    tyre_cur = tyre_con.cursor()

    # Create tables in tyre.db if not exist
    create_tables(tyre_cur)
    
    # Fetch data for completed races (2018-2025, excluding 2026 which is future)
    fetch_sessions(f1_cur, tyre_cur)
    fetch_results(f1_cur, tyre_cur)
    fetch_qualifying(f1_cur, tyre_cur)
    fetch_practice(f1_cur, tyre_cur)
    fetch_sprint(f1_cur, tyre_cur)
    fetch_sprint_qualifying(f1_cur, tyre_cur)
    fetch_weather(f1_cur, tyre_cur)
    fetch_race_status(f1_cur, tyre_cur)
    
    tyre_con.commit()
    
    # Verify counts
    verify_counts(tyre_cur)
    
    f1_con.close()
    tyre_con.close()
    print("\n✅ Fetch complete!")

def create_tables(cur):
    """Create tables in tyre.db for f1.db data"""
    
    # Sessions table (enhanced from f1.db)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS f1_sessions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            year INTEGER,
            round INTEGER,
            event TEXT,
            event_format TEXT,
            event_date TEXT,
            meeting_key INTEGER,
            expected_size INTEGER,
            n_starters INTEGER,
            created_at TEXT DEFAULT (datetime('now')),
            UNIQUE(year, round)
        )
    """)
    
    # Race results
    cur.execute("""
        CREATE TABLE IF NOT EXISTS f1_results (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            year INTEGER,
            round INTEGER,
            event TEXT,
            driver TEXT,
            team TEXT,
            grid REAL,
            finish REAL,
            created_at TEXT DEFAULT (datetime('now')),
            UNIQUE(year, round, driver)
        )
    """)
    
    # Qualifying
    cur.execute("""
        CREATE TABLE IF NOT EXISTS f1_qualifying (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            year INTEGER,
            round INTEGER,
            driver TEXT,
            driver_number INTEGER,
            team TEXT,
            q_position REAL,
            q1_s REAL,
            q2_s REAL,
            q3_s REAL,
            best_q_s REAL,
            gap_to_pole_pct REAL,
            has_qualifying_time INTEGER,
            q_position_official REAL,
            created_at TEXT DEFAULT (datetime('now')),
            UNIQUE(year, round, driver)
        )
    """)
    
    # Practice
    cur.execute("""
        CREATE TABLE IF NOT EXISTS f1_practice (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            year INTEGER,
            round INTEGER,
            driver TEXT,
            driver_number INTEGER,
            team TEXT,
            n_sessions INTEGER,
            best_practice_s REAL,
            practice_rank REAL,
            laps_completed INTEGER,
            pit_out_laps INTEGER,
            gap_to_best_pct REAL,
            has_practice_lap INTEGER,
            created_at TEXT DEFAULT (datetime('now')),
            UNIQUE(year, round, driver)
        )
    """)
    
    # Sprint
    cur.execute("""
        CREATE TABLE IF NOT EXISTS f1_sprint (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            year INTEGER,
            round INTEGER,
            driver TEXT,
            driver_number INTEGER,
            team TEXT,
            sprint_position REAL,
            sprint_status TEXT,
            sprint_grid REAL,
            sprint_points REAL,
            has_sprint_result INTEGER,
            created_at TEXT DEFAULT (datetime('now')),
            UNIQUE(year, round, driver)
        )
    """)
    
    # Sprint Qualifying
    cur.execute("""
        CREATE TABLE IF NOT EXISTS f1_sprint_qualifying (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            year INTEGER,
            round INTEGER,
            driver TEXT,
            driver_number INTEGER,
            team TEXT,
            best_sq_s REAL,
            sq_rank REAL,
            laps INTEGER,
            gap_to_best_pct REAL,
            has_sq_lap INTEGER,
            created_at TEXT DEFAULT (datetime('now')),
            UNIQUE(year, round, driver)
        )
    """)
    
    # Weather
    cur.execute("""
        CREATE TABLE IF NOT EXISTS f1_weather (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            year INTEGER,
            round INTEGER,
            event_date TEXT,
            lat REAL,
            lon REAL,
            temp_c REAL,
            humidity_pct REAL,
            rain_mm REAL,
            wind_kmh REAL,
            source TEXT,
            created_at TEXT DEFAULT (datetime('now')),
            UNIQUE(year, round)
        )
    """)
    
    # Race Status
    cur.execute("""
        CREATE TABLE IF NOT EXISTS f1_race_status (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            year INTEGER,
            round INTEGER,
            driver TEXT,
            status TEXT,
            created_at TEXT DEFAULT (datetime('now')),
            UNIQUE(year, round, driver)
        )
    """)

def fetch_sessions(f1_cur, tyre_cur):
    print("Fetching sessions...")
    f1_cur.execute("""
        SELECT year, round, event, event_format, event_date, meeting_key, 
               expected_size, n_starters
        FROM sessions
        WHERE year <= 2025
        ORDER BY year, round
    """)
    rows = f1_cur.fetchall()
    for row in rows:
        tyre_cur.execute("""
            INSERT OR IGNORE INTO f1_sessions 
            (year, round, event, event_format, event_date, meeting_key, 
             expected_size, n_starters)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """, row)
    print(f"  Inserted {len(rows)} sessions")

def fetch_results(f1_cur, tyre_cur):
    print("Fetching results...")
    f1_cur.execute("""
        SELECT year, round, event, driver, team, grid, finish
        FROM results
        WHERE year <= 2025 AND finish IS NOT NULL
        ORDER BY year, round, finish
    """)
    rows = f1_cur.fetchall()
    for row in rows:
        tyre_cur.execute("""
            INSERT OR IGNORE INTO f1_results 
            (year, round, event, driver, team, grid, finish)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, row)
    print(f"  Inserted {len(rows)} result records")

def fetch_qualifying(f1_cur, tyre_cur):
    print("Fetching qualifying...")
    f1_cur.execute("""
        SELECT year, round, driver, driver_number, team, q_position, q1_s, q2_s, 
               q3_s, best_q_s, gap_to_pole_pct, has_qualifying_time, q_position_official
        FROM qualifying
        WHERE year <= 2025
        ORDER BY year, round, q_position
    """)
    rows = f1_cur.fetchall()
    for row in rows:
        tyre_cur.execute("""
            INSERT OR IGNORE INTO f1_qualifying 
            (year, round, driver, driver_number, team, q_position, q1_s, q2_s, 
             q3_s, best_q_s, gap_to_pole_pct, has_qualifying_time, q_position_official)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, row)
    print(f"  Inserted {len(rows)} qualifying records")

def fetch_practice(f1_cur, tyre_cur):
    print("Fetching practice...")
    f1_cur.execute("""
        SELECT year, round, driver, driver_number, team, n_sessions, 
               best_practice_s, practice_rank, laps_completed, pit_out_laps,
               gap_to_best_pct, has_practice_lap
        FROM practice
        WHERE year <= 2025
        ORDER BY year, round, practice_rank
    """)
    rows = f1_cur.fetchall()
    for row in rows:
        tyre_cur.execute("""
            INSERT OR IGNORE INTO f1_practice 
            (year, round, driver, driver_number, team, n_sessions, 
             best_practice_s, practice_rank, laps_completed, pit_out_laps,
             gap_to_best_pct, has_practice_lap)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, row)
    print(f"  Inserted {len(rows)} practice records")

def fetch_sprint(f1_cur, tyre_cur):
    print("Fetching sprint...")
    f1_cur.execute("""
        SELECT year, round, driver, driver_number, team, sprint_position, 
               sprint_status, sprint_grid, sprint_points, has_sprint_result
        FROM sprint
        WHERE year <= 2025
        ORDER BY year, round, sprint_position
    """)
    rows = f1_cur.fetchall()
    for row in rows:
        tyre_cur.execute("""
            INSERT OR IGNORE INTO f1_sprint 
            (year, round, driver, driver_number, team, sprint_position, 
             sprint_status, sprint_grid, sprint_points, has_sprint_result)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, row)
    print(f"  Inserted {len(rows)} sprint records")

def fetch_sprint_qualifying(f1_cur, tyre_cur):
    print("Fetching sprint qualifying...")
    f1_cur.execute("""
        SELECT year, round, driver, driver_number, team, best_sq_s, 
               sq_rank, laps, gap_to_best_pct, has_sq_lap
        FROM sprint_qualifying
        WHERE year <= 2025
        ORDER BY year, round, sq_rank
    """)
    rows = f1_cur.fetchall()
    for row in rows:
        tyre_cur.execute("""
            INSERT OR IGNORE INTO f1_sprint_qualifying 
            (year, round, driver, driver_number, team, best_sq_s, 
             sq_rank, laps, gap_to_best_pct, has_sq_lap)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, row)
    print(f"  Inserted {len(rows)} sprint qualifying records")

def fetch_weather(f1_cur, tyre_cur):
    print("Fetching weather...")
    f1_cur.execute("""
        SELECT year, round, event_date, lat, lon, temp_c, humidity_pct, 
               rain_mm, wind_kmh, source
        FROM weather
        WHERE year <= 2025
        ORDER BY year, round
    """)
    rows = f1_cur.fetchall()
    for row in rows:
        tyre_cur.execute("""
            INSERT OR IGNORE INTO f1_weather 
            (year, round, event_date, lat, lon, temp_c, humidity_pct, 
             rain_mm, wind_kmh, source)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, row)
    print(f"  Inserted {len(rows)} weather records")

def fetch_race_status(f1_cur, tyre_cur):
    print("Fetching race status...")
    f1_cur.execute("""
        SELECT year, round, driver, status
        FROM race_status
        WHERE year <= 2025
        ORDER BY year, round
    """)
    rows = f1_cur.fetchall()
    for row in rows:
        tyre_cur.execute("""
            INSERT OR IGNORE INTO f1_race_status 
            (year, round, driver, status)
            VALUES (?, ?, ?, ?)
        """, row)
    print(f"  Inserted {len(rows)} race status records")

def verify_counts(cur):
    print("\n=== Verification ===")
    tables = ['f1_sessions', 'f1_results', 'f1_qualifying', 'f1_practice', 
              'f1_sprint', 'f1_sprint_qualifying', 'f1_weather', 'f1_race_status']
    for t in tables:
        cur.execute(f"SELECT COUNT(*) FROM {t}")
        cnt = cur.fetchone()[0]
        print(f"  {t}: {cnt:,} rows")
    
    # Check per-race counts
    cur.execute("""
        SELECT year, round, COUNT(*) as cnt 
        FROM f1_results 
        GROUP BY year, round 
        ORDER BY year, round
    """)
    for row in cur.fetchall():
        if row[2] != 20 and row[0] < 2026:
            print(f"  ⚠️ {row[0]} R{row[1]}: only {row[2]} finishers (expected 20/22)")

if __name__ == "__main__":
    main()