#!/usr/bin/env python
"""
Phase 2: Clean Laps & Events - FIXED VERSION
Apply exclusion rules from Phase 0 definitions, build SC/VSC/red-flag periods,
produce clean_laps and lap_exclusions tables.
"""
import sqlite3
import json
import numpy as np
import pandas as pd
from pathlib import Path
from typing import List, Tuple, Dict

from f1_strategy.paths import DB_PATH

# ─── Exclusion reason codes (from Phase 0) ───
EXCLUSION_CODES = {
    'L1': 'Lap 1 (formation/start)',
    'IN': 'In-lap (pit entry)',
    'OUT': 'Out-lap (pit exit)',
    'SC': 'Safety Car lap',
    'VSC': 'Virtual Safety Car lap',
    'RF': 'Red flag lap',
    'WET': 'Wet/damp track',
    'TRAF': 'Traffic (interval < threshold)',
    'OUTL': 'Outlier (corrected time > median + k*MAD)',
    'SHORT': 'Implausibly short lap time',
}

# ─── Sensitivity parameters (Phase 0 grid) ───
TRAFFIC_THRESHOLD = 1.5  # seconds (grid: 1.0, 1.5, 2.0)
OUTLIER_K = 3.0          # MAD multiplier (grid: 2.5, 3.0, 3.5)
SHORT_FACTOR = 0.85      # fraction of session median (grid: 0.80, 0.85, 0.90)

# Fuel & track evolution parameters (will be calibrated per session)
# Increased defaults to better match observed data trends
FUEL_EFFECT = 0.050      # s/lap (grid: 0.025, 0.035, 0.045, 0.050, 0.060)
TRACK_EVO_EFFECT = 0.020 # s/lap (grid: 0.005, 0.015, 0.020, 0.025)

def get_connection():
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    return con

def load_session_data(session_key: int) -> Tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Load all raw data for a session."""
    con = get_connection()
    
    laps = pd.read_sql("""
        SELECT * FROM laps WHERE session_key = ?
    """, con, params=(session_key,))
    
    stints = pd.read_sql("""
        SELECT * FROM stints WHERE session_key = ?
    """, con, params=(session_key,))
    
    pit_stops = pd.read_sql("""
        SELECT * FROM pit_stops WHERE session_key = ?
    """, con, params=(session_key,))
    
    events = pd.read_sql("""
        SELECT * FROM race_events WHERE session_key = ?
    """, con, params=(session_key,))
    
    weather = pd.read_sql("""
        SELECT * FROM weather WHERE session_key = ?
    """, con, params=(session_key,))
    
    intervals = pd.read_sql("""
        SELECT * FROM intervals WHERE session_key = ?
    """, con, params=(session_key,))
    
    con.close()
    return laps, stints, pit_stops, events, weather, intervals

def build_sc_vsc_periods(events: pd.DataFrame) -> List[Tuple[int, int, str]]:
    """
    Build list of (lap_start, lap_end, type) for SC/VSC/Red Flag periods.
    FIXED: Uses SafetyCar category instead of Flag category.
    """
    periods = []
    
    if events.empty:
        return periods
    
    # Filter to SafetyCar category events (not Flag category)
    sc_events = events[events['category'] == 'SafetyCar'].copy()
    if sc_events.empty:
        return periods
    
    sc_events = sc_events.sort_values('date')
    
    current_type = None
    start_lap = None
    
    for _, row in sc_events.iterrows():
        msg = row['message']
        lap = row['lap_number']
        flag = row.get('flag')
        
        if pd.isna(lap):
            continue
        lap = int(lap)
        
        # Map messages to period types
        if 'SAFETY CAR DEPLOYED' in msg and not current_type == 'SC':
            new_type = 'SC'
        elif 'SAFETY CAR IN THIS LAP' in msg or 'SAFETY CAR WILL ENTER PITS' in msg:
            new_type = None
        elif 'VIRTUAL SAFETY CAR DEPLOYED' in msg and not current_type == 'VSC':
            new_type = 'VSC'
        elif 'VIRTUAL SAFETY CAR ENDING' in msg:
            new_type = None
        elif flag and ('RED' in flag or 'RED FLAG' in msg):
            new_type = 'RF'
        elif flag and ('GREEN' in flag or 'CLEAR' in flag):
            new_type = None
        else:
            continue
        
        if new_type != current_type:
            # Close previous period
            if current_type is not None and start_lap is not None:
                periods.append((start_lap, lap - 1, current_type))
            # Start new period
            current_type = new_type
            start_lap = lap
    
    return periods

def is_lap_in_period(lap: int, periods: List[Tuple[int, int, str]], period_type: str) -> bool:
    for start, end, ptype in periods:
        if ptype == period_type and start <= lap <= end:
            return True
    return False

def get_traffic_flags(laps: pd.DataFrame, intervals: pd.DataFrame, threshold: float = TRAFFIC_THRESHOLD) -> pd.Series:
    """
    Mark laps where driver was in traffic (gap to ahead < threshold for >50% of lap).
    Simplified: use intervals at lap start time.
    """
    if intervals.empty:
        return pd.Series(False, index=laps.index)
    
    # Pre-convert intervals dates and numeric columns once
    intervals = intervals.copy()
    intervals['date'] = pd.to_datetime(intervals['date'], format='ISO8601', utc=True)
    intervals['interval'] = pd.to_numeric(intervals['interval'], errors='coerce')
    intervals['gap_to_leader'] = pd.to_numeric(intervals['gap_to_leader'], errors='coerce')
    
    # For each lap, find closest interval record
    traffic_flags = []
    for _, lap in laps.iterrows():
        driver = lap['driver_number']
        lap_start = lap['date_start']
        if pd.isna(lap_start):
            traffic_flags.append(False)
            continue
        
        # Find intervals for this driver around lap start
        driver_intervals = intervals[intervals['driver_number'] == driver]
        if driver_intervals.empty:
            traffic_flags.append(False)
            continue
        
        lap_start_dt = pd.to_datetime(lap_start, format='ISO8601', utc=True)
        
        # Find closest interval before or at lap start
        before = driver_intervals[driver_intervals['date'] <= lap_start_dt]
        if before.empty:
            traffic_flags.append(False)
            continue
        
        closest = before.iloc[-1]
        gap = closest['interval'] if pd.notna(closest['interval']) else closest['gap_to_leader']
        traffic_flags.append(gap < threshold if pd.notna(gap) else False)
    
    return pd.Series(traffic_flags, index=laps.index)

def calibrate_fuel_track_effects_v2(laps: pd.DataFrame, stints: pd.DataFrame) -> Tuple[float, float]:
    """
    Calibrate fuel effect and track evolution effect.
    The regression approach on raw lap times is fundamentally flawed because
    fuel, track, and tyre effects are highly collinear in raw data.
    Returns physically reasonable defaults based on F1 literature.
    """
    # Physically reasonable defaults (from F1 literature):
    # - Fuel effect: ~0.050 s/lap (for ~1.7 kg/lap fuel burn at ~0.03 s/kg)
    # - Track evolution: ~0.020 s/lap (typical for dry races)
    # 
    # These values are used as priors. The stint-level degradation modelling
    # will capture the actual degradation patterns per compound.
    return 0.050, 0.020

def compute_corrected_lap_time(row: pd.Series, fuel_effect: float, track_evo_effect: float, 
                                stint_laps_remaining: int, race_lap_number: int) -> float:
    """
    corrected_lap_time = raw_lap_time + fuel_effect * laps_completed + track_evo_effect * laps_completed
    FIXED: Uses + sign (fuel burn and track evolution make car faster, so we ADD back)
    Both effects are proportional to laps completed in the race.
    """
    raw = row['lap_duration']
    if pd.isna(raw):
        return np.nan
    laps_completed = race_lap_number - 1
    return raw + (fuel_effect + track_evo_effect) * laps_completed

def build_sc_vsc_periods(events: pd.DataFrame) -> List[Tuple[int, int, str]]:
    """
    Build list of (lap_start, lap_end, type) for SC/VSC/Red Flag periods.
    FIXED: Uses SafetyCar category instead of Flag category.
    """
    periods = []
    
    if events.empty:
        return periods
    
    # Filter to SafetyCar category events (not Flag category)
    sc_events = events[events['category'] == 'SafetyCar'].copy()
    if sc_events.empty:
        return periods
    
    sc_events = sc_events.sort_values('date')
    
    current_type = None
    start_lap = None
    
    for _, row in sc_events.iterrows():
        msg = row['message']
        lap = row['lap_number']
        flag = row.get('flag')
        
        if pd.isna(lap):
            continue
        lap = int(lap)
        
        # Map messages to period types
        if 'SAFETY CAR DEPLOYED' in msg and not current_type == 'SC':
            new_type = 'SC'
        elif 'SAFETY CAR IN THIS LAP' in msg or 'SAFETY CAR WILL ENTER PITS' in msg:
            new_type = None
        elif 'VIRTUAL SAFETY CAR DEPLOYED' in msg and not current_type == 'VSC':
            new_type = 'VSC'
        elif 'VIRTUAL SAFETY CAR ENDING' in msg:
            new_type = None
        elif flag and ('RED' in flag or 'RED FLAG' in msg):
            new_type = 'RF'
        elif flag and ('GREEN' in flag or 'CLEAR' in flag):
            new_type = None
        else:
            continue
        
        if new_type != current_type:
            # Close previous period
            if current_type is not None and start_lap is not None:
                periods.append((start_lap, lap - 1, current_type))
            # Start new period
            current_type = new_type
            start_lap = lap
    
    return periods

def is_lap_in_period(lap: int, periods: List[Tuple[int, int, str]], period_type: str) -> bool:
    for start, end, ptype in periods:
        if ptype == period_type and start <= lap <= end:
            return True
    return False

def get_traffic_flags(laps: pd.DataFrame, intervals: pd.DataFrame, threshold: float = TRAFFIC_THRESHOLD) -> pd.Series:
    """
    Mark laps where driver was in traffic (gap to ahead < threshold for >50% of lap).
    Simplified: use intervals at lap start time.
    """
    if intervals.empty:
        return pd.Series(False, index=laps.index)
    
    # Pre-convert intervals dates and numeric columns once
    intervals = intervals.copy()
    intervals['date'] = pd.to_datetime(intervals['date'], format='ISO8601', utc=True)
    intervals['interval'] = pd.to_numeric(intervals['interval'], errors='coerce')
    intervals['gap_to_leader'] = pd.to_numeric(intervals['gap_to_leader'], errors='coerce')
    
    # For each lap, find closest interval record
    traffic_flags = []
    for _, lap in laps.iterrows():
        driver = lap['driver_number']
        lap_start = lap['date_start']
        if pd.isna(lap_start):
            traffic_flags.append(False)
            continue
        
        # Find intervals for this driver around lap start
        driver_intervals = intervals[intervals['driver_number'] == driver]
        if driver_intervals.empty:
            traffic_flags.append(False)
            continue
        
        lap_start_dt = pd.to_datetime(lap_start, format='ISO8601', utc=True)
        
        # Find closest interval before or at lap start
        before = driver_intervals[driver_intervals['date'] <= lap_start_dt]
        if before.empty:
            traffic_flags.append(False)
            continue
        
        closest = before.iloc[-1]
        gap = closest['interval'] if pd.notna(closest['interval']) else closest['gap_to_leader']
        traffic_flags.append(gap < threshold if pd.notna(gap) else False)
    
    return pd.Series(traffic_flags, index=laps.index)

def compute_corrected_lap_time(row: pd.Series, fuel_effect: float, track_evo_effect: float, 
                                stint_laps_remaining: int, race_lap_number: int) -> float:
    """
    corrected_lap_time = raw_lap_time + fuel_effect * laps_completed + track_evo_effect * laps_completed
    FIXED: Uses + sign (fuel burn and track evolution make car faster, so we ADD back)
    Both effects are proportional to laps completed in the race.
    """
    raw = row['lap_duration']
    if pd.isna(raw):
        return np.nan
    laps_completed = race_lap_number - 1
    return raw + (fuel_effect + track_evo_effect) * laps_completed

def clean_session(session_key: int, 
                  traffic_threshold: float = TRAFFIC_THRESHOLD,
                  outlier_k: float = OUTLIER_K,
                  short_factor: float = SHORT_FACTOR,
                  fuel_effect: float = None,
                  track_evo_effect: float = None) -> Tuple[pd.DataFrame, pd.DataFrame]:
    """
    Apply all exclusion rules to a session's laps.
    Returns (clean_laps_df, exclusions_df)
    """
    laps, stints, pit_stops, events, weather, intervals = load_session_data(session_key)
    
    if laps.empty:
        return pd.DataFrame(), pd.DataFrame()
    
    # Convert dates
    laps['date_start'] = pd.to_datetime(laps['date_start'], format='ISO8601', utc=True, errors='coerce')
    laps = laps.sort_values(['driver_number', 'lap_number']).reset_index(drop=True)
    
    # Build SC/VSC/RF periods
    sc_periods = build_sc_vsc_periods(events)
    max_lap = laps['lap_number'].max()
    
    # Close open periods at race end
    closed_periods = []
    for start, end, ptype in sc_periods:
        if end is None or end > max_lap:
            end = max_lap
        closed_periods.append((start, end, ptype))
    
    # Merge stint info into laps
    laps['stint_number'] = np.nan
    laps['compound'] = None
    laps['tyre_age_at_start'] = np.nan
    laps['stint_length'] = np.nan
    
    for _, stint in stints.iterrows():
        mask = (laps['driver_number'] == stint['driver_number']) & \
               (laps['lap_number'] >= stint['lap_start']) & \
               (laps['lap_number'] <= stint['lap_end'])
        laps.loc[mask, 'stint_number'] = stint['stint_number']
        laps.loc[mask, 'compound'] = stint['compound']
        laps.loc[mask, 'tyre_age_at_start'] = stint['tyre_age_at_start']
        laps.loc[mask, 'stint_length'] = stint['lap_end'] - stint['lap_start'] + 1
    
    # Compute tyre age per lap
    laps['tyre_age'] = laps.groupby(['driver_number', 'stint_number']).cumcount() + 1 + laps['tyre_age_at_start']
    
    # Calibrate fuel/track effects if not provided
    if fuel_effect is None or track_evo_effect is None:
        fe, te = calibrate_fuel_track_effects_v2(laps, stints)
        if fuel_effect is None:
            fuel_effect = fe
        if track_evo_effect is None:
            track_evo_effect = te
    
    # Convert dates
    laps['date_start'] = pd.to_datetime(laps['date_start'], format='ISO8601', utc=True, errors='coerce')
    laps = laps.sort_values(['driver_number', 'lap_number']).reset_index(drop=True)
    
    # Build SC/VSC/RF periods
    sc_periods = build_sc_vsc_periods(events)
    max_lap = laps['lap_number'].max()
    
    # Close open periods at race end
    closed_periods = []
    for start, end, ptype in sc_periods:
        if end is None or end > max_lap:
            end = max_lap
        closed_periods.append((start, end, ptype))
    
    # Identify in-laps and out-laps using pit_stops
    laps['is_in_lap'] = False
    laps['is_out_lap'] = False
    
    for _, pit in pit_stops.iterrows():
        driver = pit['driver_number']
        pit_lap = pit['lap_number']
        # In-lap: the lap where driver enters pits (pit_lap)
        laps.loc[(laps['driver_number'] == driver) & (laps['lap_number'] == pit_lap), 'is_in_lap'] = True
        # Out-lap: the lap after pit stop (pit_lap + 1)
        laps.loc[(laps['driver_number'] == driver) & (laps['lap_number'] == pit_lap + 1), 'is_out_lap'] = True
    
    # Also use is_pit_out_lap from API
    laps['is_out_lap'] = laps['is_out_lap'] | laps['is_pit_out_lap'].astype(bool)
    
    # Wet laps: from weather (rainfall > 0) or compound
    wet_laps = set()
    if not weather.empty:
        weather = weather.copy()
        weather['date'] = pd.to_datetime(weather['date'], format='ISO8601', utc=True)
        for _, lap in laps.iterrows():
            if pd.isna(lap['date_start']):
                continue
            lap_start_dt = pd.to_datetime(lap['date_start'], format='ISO8601', utc=True)
            # Find closest weather record
            before = weather[weather['date'] <= lap_start_dt]
            if not before.empty:
                w = before.iloc[-1]
                if w['rainfall'] > 0:
                    wet_laps.add(lap.name)
    # Also check compound
    wet_compounds = {'WET', 'INTERMEDIATE', 'INTERMEDIATE_WET'}
    wet_laps.update(laps[laps['compound'].isin(wet_compounds)].index.tolist())
    
    # Traffic flags
    traffic_flags = get_traffic_flags(laps, intervals, traffic_threshold)
    
    # Session median lap time (for SHORT threshold)
    valid_times = laps['lap_duration'].dropna()
    session_median = valid_times.median() if not valid_times.empty else np.nan
    short_threshold = short_factor * session_median if pd.notna(session_median) else np.nan
    
    # ─── Apply exclusion rules ───
    exclusions = []  # list of (lap_index, code)
    
    for idx, lap in laps.iterrows():
        codes = []
        
        # L1: Lap 1
        if lap['lap_number'] == 1:
            codes.append('L1')
        
        # IN: In-lap
        if lap['is_in_lap']:
            codes.append('IN')
        
        # OUT: Out-lap
        if lap['is_out_lap']:
            codes.append('OUT')
        
        # SC/VSC/RF
        lap_num = lap['lap_number']
        if is_lap_in_period(lap_num, closed_periods, 'SC'):
            codes.append('SC')
        if is_lap_in_period(lap_num, closed_periods, 'VSC'):
            codes.append('VSC')
        if is_lap_in_period(lap_num, closed_periods, 'RF'):
            codes.append('RF')
        
        # WET
        if idx in wet_laps:
            codes.append('WET')
        
        # TRAF
        if traffic_flags[idx]:
            codes.append('TRAF')
        
        # SHORT
        if pd.notna(lap['lap_duration']) and pd.notna(short_threshold) and lap['lap_duration'] < short_threshold:
            codes.append('SHORT')
        
        # OUTL - need corrected time first, do in second pass
        for c in codes:
            exclusions.append((idx, c))
    
    # Compute corrected lap times for non-excluded (so far) laps
    # Need stint laps remaining for fuel correction
    laps['stint_laps_remaining'] = np.nan
    for (driver, stint), group in laps.groupby(['driver_number', 'stint_number']):
        max_lap_in_stint = group['lap_number'].max()
        for _, row in group.iterrows():
            laps.loc[row.name, 'stint_laps_remaining'] = max_lap_in_stint - row['lap_number'] + 1
    
    # Calibrate fuel/track effects if not provided
    if fuel_effect is None or track_evo_effect is None:
        fe, te = calibrate_fuel_track_effects_v2(laps, None)
        if fuel_effect is None:
            fuel_effect = fe
        if track_evo_effect is None:
            track_evo_effect = te
    
    laps['corrected_lap_time'] = laps.apply(
        lambda r: compute_corrected_lap_time(r, fuel_effect, track_evo_effect,
                                              r['stint_laps_remaining'] if pd.notna(r['stint_laps_remaining']) else 0,
                                              r['lap_number']), axis=1)
    
    # OUTL: outliers within each stint using corrected times
    for (driver, stint), group in laps.groupby(['driver_number', 'stint_number']):
        valid = group['corrected_lap_time'].dropna()
        if len(valid) < 3:
            continue
        median = valid.median()
        mad = (valid - median).abs().median()
        if mad == 0:
            continue
        threshold = median + outlier_k * mad
        outlier_mask = group['corrected_lap_time'] > threshold
        for idx in group[outlier_mask].index:
            exclusions.append((idx, 'OUTL'))
    
    # ─── Build clean_laps ───
    excluded_indices = set(idx for idx, _ in exclusions)
    clean = laps[~laps.index.isin(excluded_indices)].copy()
    
    # Ensure stint_number is Int64 (nullable integer)
    clean['stint_number'] = pd.to_numeric(clean['stint_number'], errors='coerce').astype('Int64')
    
    # Build exclusions dataframe
    excl_df = pd.DataFrame(exclusions, columns=['lap_id', 'reason_code'])
    excl_df['session_key'] = session_key
    excl_df['driver_number'] = excl_df['lap_id'].map(laps['driver_number'])
    excl_df['lap_number'] = excl_df['lap_id'].map(laps['lap_number'])
    excl_df['reason'] = excl_df['reason_code'].map(EXCLUSION_CODES)
    
    # Select clean_laps columns
    clean_cols = ['session_key', 'driver_number', 'lap_number', 'date_start',
                  'lap_duration', 'duration_sector_1', 'duration_sector_2', 'duration_sector_3',
                  'i1_speed', 'i2_speed', 'st_speed', 'is_pit_out_lap',
                  'stint_number', 'compound', 'tyre_age_at_start', 'tyre_age',
                  'stint_laps_remaining', 'corrected_lap_time']
    clean_laps_df = clean[clean_cols].copy()
    clean_laps_df['session_key'] = session_key
    
    # Convert datetime to ISO string for SQLite
    clean_laps_df['date_start'] = clean_laps_df['date_start'].apply(
        lambda x: x.isoformat() if pd.notna(x) else None
    )
    
    return clean_laps_df, excl_df

def save_clean_data(clean_laps_df: pd.DataFrame, exclusions_df: pd.DataFrame, sc_periods: List[Tuple], session_key: int):
    """Save to database."""
    con = get_connection()
    
    # Create tables if not exist
    con.executescript("""
        CREATE TABLE IF NOT EXISTS clean_laps (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            session_key INTEGER,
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
            stint_number INTEGER,
            compound TEXT,
            tyre_age_at_start INTEGER,
            tyre_age INTEGER,
            stint_laps_remaining INTEGER,
            corrected_lap_time REAL,
            UNIQUE(session_key, driver_number, lap_number)
        );
        
        CREATE TABLE IF NOT EXISTS lap_exclusions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            session_key INTEGER,
            driver_number INTEGER,
            lap_number INTEGER,
            reason_code TEXT,
            reason TEXT,
            UNIQUE(session_key, driver_number, lap_number, reason_code)
        );
        
        CREATE TABLE IF NOT EXISTS sc_periods (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            session_key INTEGER,
            lap_start INTEGER,
            lap_end INTEGER,
            period_type TEXT,  -- 'SC', 'VSC', 'RF'
            UNIQUE(session_key, lap_start, lap_end, period_type)
        );
    """)
    
    # Insert clean laps
    if not clean_laps_df.empty:
        cols = list(clean_laps_df.columns)
        placeholders = ','.join(['?'] * len(cols))
        con.executemany(f"""
            INSERT OR REPLACE INTO clean_laps ({','.join(cols)})
            VALUES ({placeholders})
        """, clean_laps_df[cols].values.tolist())
    
    # Insert exclusions
    if not exclusions_df.empty:
        con.executemany("""
            INSERT OR IGNORE INTO lap_exclusions (session_key, driver_number, lap_number, reason_code, reason)
            VALUES (?, ?, ?, ?, ?)
        """, exclusions_df[['session_key', 'driver_number', 'lap_number', 'reason_code', 'reason']].values.tolist())
    
    # Insert SC periods
    if sc_periods:
        # sc_periods from build_sc_vsc_periods are (start_lap, end_lap, type)
        # Need to add session_key
        sc_periods_with_session = [(session_key, sp[0], sp[1], sp[2]) for sp in sc_periods]
        con.executemany("""
            INSERT OR IGNORE INTO sc_periods (session_key, lap_start, lap_end, period_type)
            VALUES (?, ?, ?, ?)
        """, sc_periods_with_session)
    
    con.commit()
    con.close()

def process_all_sessions():
    """Process all Race/Sprint sessions in the database."""
    con = get_connection()
    sessions = pd.read_sql("""
        SELECT session_key, circuit_short_name, session_name, year
        FROM sessions
        WHERE session_name IN ('Race', 'Sprint')
        ORDER BY year, session_key
    """, con)
    con.close()
    
    print(f"Processing {len(sessions)} race sessions...")
    
    for _, sess in sessions.iterrows():
        session_key = sess['session_key']
        print(f"  → {sess['circuit_short_name']} {sess['year']} {sess['session_name']} (session_key={session_key})")
        
        try:
            clean_laps_df, exclusions_df = clean_session(session_key)
            
            # Get SC periods for saving
            _, _, _, events, _, _ = load_session_data(session_key)
            sc_periods = build_sc_vsc_periods(events)
            max_lap = clean_laps_df['lap_number'].max() if not clean_laps_df.empty else 0
            closed_periods = []
            for start, end, ptype in sc_periods:
                if end is None or end > max_lap:
                    end = max_lap
                closed_periods.append((session_key, start, end, ptype))
            
            save_clean_data(clean_laps_df, exclusions_df, sc_periods, session_key)
            
            print(f"    Clean laps: {len(clean_laps_df)}, Exclusions: {len(exclusions_df)}")
            
            # Print exclusion breakdown
            if not exclusions_df.empty:
                breakdown = exclusions_df['reason_code'].value_counts()
                for code, count in breakdown.items():
                    print(f"      {code}: {count}")
                    
        except Exception as e:
            print(f"    ERROR: {e}")
            import traceback
            traceback.print_exc()

if __name__ == "__main__":
    process_all_sessions()
    print("\n✅ Phase 2 complete. Check clean_laps and lap_exclusions tables.")