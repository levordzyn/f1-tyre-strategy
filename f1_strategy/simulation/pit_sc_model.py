#!/usr/bin/env python
"""
Phase 6: Pit Loss & Safety Car Models - FINAL VERSION
- Pit loss per circuit: from pit stop data + lap time delta around stops (FIXED using raw laps + stints)
- SC/VSC process: per-lap probability, duration distribution, effect on lap times & pit cost
- FIXES: 
  - Delta pit loss method now properly uses raw laps + stints for reference laps
  - SC/VSC slowdown measured from RAW laps (not clean_laps which excludes SC/VSC)
  - SC/VSC effect on lap times measured independently
  - Circuit-specific models for pit loss, SC/VSC rates
  - Clean sc_periods table (no overlaps, proper types)
"""
import sqlite3
import numpy as np
import pandas as pd
from pathlib import Path
from typing import List, Dict, Tuple
from scipy.stats import gamma
import warnings
warnings.filterwarnings('ignore')

from f1_strategy.paths import DB_PATH

def get_connection():
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    return con

# ─── 1. Pit Loss Model (FIXED) ───
def estimate_pit_loss_detailed() -> pd.DataFrame:
    """
    Estimate pit stop time loss per circuit using two methods:
    (a) Direct pit_duration from /pit endpoint
    (b) Lap time delta: compare in-lap + out-lap vs. normal laps FROM SAME STINT (using raw laps + stints)
    """
    con = get_connection()
    
    # Method (a): Direct pit duration
    pits = pd.read_sql("""
        SELECT ps.session_key, ps.driver_number, ps.lap_number, ps.pit_duration,
               ps.lane_duration, ps.stop_duration,
               s.circuit_short_name, s.year
        FROM pit_stops ps
        JOIN sessions s ON ps.session_key = s.session_key
        WHERE ps.pit_duration IS NOT NULL AND ps.pit_duration > 15 AND ps.pit_duration < 40
    """, con)
    
    # Get raw laps (includes in/out laps)
    raw_laps = pd.read_sql("""
        SELECT l.session_key, l.driver_number, l.lap_number, l.lap_duration
        FROM laps l
        WHERE l.lap_duration IS NOT NULL
    """, con)
    
    # Get stints to know stint boundaries
    stints = pd.read_sql("""
        SELECT session_key, driver_number, lap_start, lap_end, stint_number, compound
        FROM stints
    """, con)
    
    con.close()
    
    # (a) Direct pit duration stats per circuit
    pit_stats = pits.groupby('circuit_short_name')['pit_duration'].agg(
        median='median', mean='mean', std='std', count='count',
        q25=lambda x: x.quantile(0.25), q75=lambda x: x.quantile(0.75)
    ).reset_index()
    pit_stats.columns = ['circuit', 'pit_median', 'pit_mean', 'pit_std', 'pit_count', 'pit_q25', 'pit_q75']
    pit_stats['pit_se'] = pit_stats['pit_std'] / np.sqrt(pit_stats['pit_count'])
    
    # (b) Lap time delta method: for each pit stop, compare in-lap + out-lap vs expected from same stint
    delta_results = []
    for _, pit in pits.iterrows():
        session_key = pit['session_key']
        driver = pit['driver_number']
        pit_lap = pit['lap_number']
        
        driver_raw = raw_laps[(raw_laps['session_key'] == session_key) & 
                              (raw_laps['driver_number'] == driver)]
        
        # Find the stint containing the pit lap
        pit_stint = stints[(stints['session_key'] == session_key) & 
                           (stints['driver_number'] == driver) & 
                           (stints['lap_start'] <= pit_lap) & 
                           (stints['lap_end'] >= pit_lap)]
        
        if pit_stint.empty:
            continue
        
        stint_info = pit_stint.iloc[0]
        
        # Get all laps in this stint
        stint_laps = driver_raw[(driver_raw['lap_number'] >= stint_info['lap_start']) & 
                                (driver_raw['lap_number'] <= stint_info['lap_end'])]
        
        # Exclude in-lap and out-lap
        normal_laps = stint_laps[(stint_laps['lap_number'] != pit_lap) & 
                                 (stint_laps['lap_number'] != pit_lap + 1)]
        
        if len(normal_laps) < 3:
            continue
        
        expected = normal_laps['lap_duration'].median()
        
        in_lap = driver_raw[driver_raw['lap_number'] == pit_lap]
        out_lap = driver_raw[driver_raw['lap_number'] == pit_lap + 1]
        
        if in_lap.empty or out_lap.empty:
            continue
        
        in_time = in_lap['lap_duration'].values[0]
        out_time = out_lap['lap_duration'].values[0]
        
        pit_loss = (in_time + out_time) - 2 * expected
        
        delta_results.append({
            'session_key': session_key,
            'driver_number': driver,
            'lap_number': pit_lap,
            'circuit': pit['circuit_short_name'],
            'pit_loss_delta': pit_loss,
            'pit_duration': pit['pit_duration'],
            'expected_lap': expected,
            'in_time': in_time,
            'out_time': out_time
        })
    
    delta_df = pd.DataFrame(delta_results)
    
    if not delta_df.empty:
        delta_stats = delta_df.groupby('circuit')['pit_loss_delta'].agg(
            median='median', mean='mean', std='std', count='count'
        ).reset_index()
        delta_stats.columns = ['circuit', 'delta_median', 'delta_mean', 'delta_std', 'delta_count']
        delta_stats['delta_se'] = delta_stats['delta_std'] / np.sqrt(delta_stats['delta_count'])
        
        combined = pit_stats.merge(delta_stats, on='circuit', how='outer')
    else:
        combined = pit_stats
        combined['delta_median'] = np.nan
        combined['delta_mean'] = np.nan
        combined['delta_std'] = np.nan
        combined['delta_count'] = 0
        combined['delta_se'] = np.nan
    
    # Best estimate: prefer delta method, fallback to direct pit duration
    combined['pit_loss_best'] = combined['delta_median'].fillna(combined['pit_median'])
    combined['pit_loss_se_best'] = combined['delta_se'].fillna(combined['pit_se'])
    
    return combined


# ─── 2. Safety Car / VSC Model (FIXED) ───
def extract_sc_vsc_events() -> pd.DataFrame:
    """Use cleaned sc_periods table."""
    con = get_connection()
    sc_periods = pd.read_sql("SELECT * FROM sc_periods", con)
    con.close()
    return sc_periods


def fit_sc_model(sc_periods: pd.DataFrame, total_races: int, total_laps: int) -> Dict:
    """Fit SC/VSC process model."""
    if sc_periods.empty:
        return {'sc_rate_per_lap': 0, 'vsc_rate_per_lap': 0, 'sc_duration_params': {}, 'vsc_duration_params': {}}
    
    # Per-lap probability
    sc_count = len(sc_periods[sc_periods['type'] == 'SC'])
    vsc_count = len(sc_periods[sc_periods['type'] == 'VSC'])
    rf_count = len(sc_periods[sc_periods['type'] == 'RF'])
    
    sc_rate = sc_count / total_laps if total_laps > 0 else 0
    vsc_rate = vsc_count / total_laps if total_laps > 0 else 0
    rf_rate = rf_count / total_laps if total_laps > 0 else 0
    
    # Duration distributions (in laps)
    sc_durations = sc_periods[sc_periods['type'] == 'SC']['lap_end'] - sc_periods[sc_periods['type'] == 'SC']['lap_start'] + 1
    vsc_durations = sc_periods[sc_periods['type'] == 'VSC']['lap_end'] - sc_periods[sc_periods['type'] == 'VSC']['lap_start'] + 1
    rf_durations = sc_periods[sc_periods['type'] == 'RF']['lap_end'] - sc_periods[sc_periods['type'] == 'RF']['lap_start'] + 1
    
    # Fit Gamma distribution to durations
    def fit_gamma(data):
        if len(data) < 2:
            return {'shape': 1, 'scale': 1}
        shape, loc, scale = gamma.fit(data, floc=0)
        return {'shape': shape, 'scale': scale, 'mean': shape*scale}
    
    sc_dur_params = fit_gamma(sc_durations.values) if len(sc_durations) > 0 else {}
    vsc_dur_params = fit_gamma(vsc_durations.values) if len(vsc_durations) > 0 else {}
    rf_dur_params = fit_gamma(rf_durations.values) if len(rf_durations) > 0 else {}
    
    return {
        'sc_rate_per_lap': sc_rate,
        'vsc_rate_per_lap': vsc_rate,
        'rf_rate_per_lap': rf_rate,
        'sc_count': sc_count,
        'vsc_count': vsc_count,
        'rf_count': rf_count,
        'sc_duration_params': sc_dur_params,
        'vsc_duration_params': vsc_dur_params,
        'rf_duration_params': rf_dur_params,
        'sc_mean_duration': sc_durations.mean() if len(sc_durations) > 0 else 0,
        'vsc_mean_duration': vsc_durations.mean() if len(vsc_durations) > 0 else 0,
        'rf_mean_duration': rf_durations.mean() if len(rf_durations) > 0 else 0
    }


def sc_effect_on_lap_times() -> Dict:
    """
    Estimate SC/VSC effect on lap times (how much slower).
    Uses RAW laps data (includes SC/VSC laps which are excluded from clean_laps).
    """
    con = get_connection()
    
    sc_periods = pd.read_sql("SELECT * FROM sc_periods", con)
    raw_laps = pd.read_sql("""
        SELECT l.session_key, l.driver_number, l.lap_number, l.lap_duration
        FROM laps l
        WHERE l.lap_duration IS NOT NULL
    """, con)
    con.close()
    
    if sc_periods.empty or raw_laps.empty:
        return {'sc_slowdown': 0.5, 'vsc_slowdown': 0.3, 'normal_median': 90.0}
    
    # Mark laps with period type - vectorized approach
    raw_laps['period_type'] = 'normal'
    
    for _, period in sc_periods.iterrows():
        mask = (raw_laps['session_key'] == period['session_key']) & \
               (raw_laps['lap_number'] >= period['lap_start']) & \
               (raw_laps['lap_number'] <= period['lap_end'])
        raw_laps.loc[mask, 'period_type'] = period['type']
    
    # Compare median lap times
    sc_laps = raw_laps[raw_laps['period_type'] == 'SC']['lap_duration']
    vsc_laps = raw_laps[raw_laps['period_type'] == 'VSC']['lap_duration']
    normal_laps = raw_laps[raw_laps['period_type'] == 'normal']['lap_duration']
    
    normal_median = normal_laps.median()
    sc_slowdown = sc_laps.median() - normal_median if len(sc_laps) > 10 else 0.5
    vsc_slowdown = vsc_laps.median() - normal_median if len(vsc_laps) > 10 else 0.3
    
    return {
        'sc_slowdown': max(0, sc_slowdown),
        'vsc_slowdown': max(0, vsc_slowdown),
        'normal_median': normal_median
    }


# ─── 3. Circuit-Specific Models ───
def fit_circuit_specific_models(pit_loss_df: pd.DataFrame) -> pd.DataFrame:
    """Estimate per-circuit pit loss, SC/VSC rates."""
    con = get_connection()
    
    # Total laps per circuit (base table - all circuits with race/sprint data)
    total_laps_circuit = pd.read_sql("""
        SELECT s.circuit_short_name as circuit, SUM(st.lap_end - st.lap_start + 1) as total_laps
        FROM stints st
        JOIN sessions s ON st.session_key = s.session_key
        WHERE s.session_name IN ('Race', 'Sprint')
        GROUP BY s.circuit_short_name
    """, con)
    
    # Circuit-specific SC/VSC rates (LEFT JOIN to keep all circuits)
    sc_vsc_circuit = pd.read_sql("""
        SELECT s.circuit_short_name as circuit,
               COUNT(CASE WHEN sp.type = 'SC' THEN 1 END) as sc_count,
               COUNT(CASE WHEN sp.type = 'VSC' THEN 1 END) as vsc_count,
               COUNT(CASE WHEN sp.type = 'RF' THEN 1 END) as rf_count,
               SUM(CASE WHEN sp.type = 'SC' THEN sp.lap_end - sp.lap_start + 1 ELSE 0 END) as sc_laps,
               SUM(CASE WHEN sp.type = 'VSC' THEN sp.lap_end - sp.lap_start + 1 ELSE 0 END) as vsc_laps,
               SUM(CASE WHEN sp.type = 'RF' THEN sp.lap_end - sp.lap_start + 1 ELSE 0 END) as rf_laps
        FROM sc_periods sp
        JOIN sessions s ON sp.session_key = s.session_key
        WHERE s.session_name IN ('Race', 'Sprint')
        GROUP BY s.circuit_short_name
    """, con)
    con.close()
    
    # Merge: start with total_laps_circuit, left join sc_vsc_circuit
    circuit_models = total_laps_circuit.merge(sc_vsc_circuit, on='circuit', how='left')
    
    # Merge with pit loss data
    pit_loss_simple = pit_loss_df[['circuit', 'pit_loss_best', 'pit_loss_se_best']].copy()
    circuit_models = circuit_models.merge(pit_loss_simple, on='circuit', how='left')
    
    # Fill NaN for circuits with no SC/VSC events
    circuit_models = circuit_models.fillna(0)
    
    # Compute per-circuit rates
    circuit_models['sc_rate_per_lap'] = circuit_models['sc_count'] / circuit_models['total_laps']
    circuit_models['vsc_rate_per_lap'] = circuit_models['vsc_count'] / circuit_models['total_laps']
    circuit_models['rf_rate_per_lap'] = circuit_models['rf_count'] / circuit_models['total_laps']
    
    return circuit_models


def save_pit_sc_results(pit_loss_df: pd.DataFrame, sc_model: Dict, sc_effect: Dict, circuit_models: pd.DataFrame):
    con = get_connection()
    cur = con.cursor()
    
    # Clear existing data
    cur.execute("DELETE FROM pit_loss_model")
    cur.execute("DELETE FROM sc_vsc_model")
    cur.execute("DELETE FROM circuit_sc_vsc_model")
    
    # Pit loss
    cur.execute("""
        CREATE TABLE IF NOT EXISTS pit_loss_model (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            circuit TEXT, pit_median REAL, pit_mean REAL, pit_std REAL, pit_count INTEGER,
            pit_q25 REAL, pit_q75 REAL, pit_se REAL,
            delta_median REAL, delta_mean REAL, delta_std REAL, delta_count INTEGER,
            delta_se REAL, pit_loss_best REAL, pit_loss_se_best REAL,
            created_at TEXT DEFAULT (datetime('now'))
        )
    """)
    for _, row in pit_loss_df.iterrows():
        cur.execute("""
            INSERT INTO pit_loss_model
            (circuit, pit_median, pit_mean, pit_std, pit_count, pit_q25, pit_q75, pit_se,
             delta_median, delta_mean, delta_std, delta_count, delta_se,
             pit_loss_best, pit_loss_se_best, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, datetime('now'))
        """, (row['circuit'], row['pit_median'], row['pit_mean'], row['pit_std'], row['pit_count'],
              row['pit_q25'], row['pit_q75'], row['pit_se'],
              row.get('delta_median'), row.get('delta_mean'), row.get('delta_std'), 
              row.get('delta_count'), row.get('delta_se'),
              row['pit_loss_best'], row['pit_loss_se_best']))
    
    # SC model
    cur.execute("""
        CREATE TABLE IF NOT EXISTS sc_vsc_model (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            param_name TEXT, param_value REAL, created_at TEXT DEFAULT (datetime('now'))
        )
    """)
    for k, v in sc_model.items():
        if isinstance(v, dict):
            for k2, v2 in v.items():
                cur.execute("INSERT INTO sc_vsc_model (param_name, param_value) VALUES (?, ?)", 
                           (f"{k}.{k2}", float(v2) if v2 is not None else None))
        else:
            cur.execute("INSERT INTO sc_vsc_model (param_name, param_value) VALUES (?, ?)", 
                       (k, float(v) if v is not None else None))
    
    # Circuit models
    cur.execute("""
        CREATE TABLE IF NOT EXISTS circuit_sc_vsc_model (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            circuit TEXT,
            pit_loss REAL,
            pit_loss_se REAL,
            sc_rate REAL,
            vsc_rate REAL,
            rf_rate REAL,
            sc_count INTEGER,
            vsc_count INTEGER,
            rf_count INTEGER,
            sc_laps INTEGER,
            vsc_laps INTEGER,
            rf_laps INTEGER,
            total_laps INTEGER,
            created_at TEXT DEFAULT (datetime('now'))
        )
    """)
    for _, row in circuit_models.iterrows():
        cur.execute("""
            INSERT OR REPLACE INTO circuit_sc_vsc_model 
            (circuit, pit_loss, pit_loss_se, sc_rate, vsc_rate, rf_rate,
             sc_count, vsc_count, rf_count, sc_laps, vsc_laps, rf_laps, total_laps)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (row['circuit'], row.get('pit_loss_best'), row.get('pit_loss_se_best'),
              row.get('sc_rate_per_lap'), row.get('vsc_rate_per_lap'), row.get('rf_rate_per_lap'),
              row.get('sc_count'), row.get('vsc_count'), row.get('rf_count'),
              row.get('sc_laps'), row.get('vsc_laps'), row.get('rf_laps'),
              row.get('total_laps')))
    
    # SC effect
    for k, v in sc_effect.items():
        cur.execute("INSERT INTO sc_vsc_model (param_name, param_value) VALUES (?, ?)", 
                   (f"effect.{k}", float(v) if v is not None else None))
    
    con.commit()
    con.close()


def main():
    print("=" * 60)
    print("Phase 6: Pit Loss & Safety Car Models (FINAL)")
    print("=" * 60)
    
    # 1. Pit loss
    print("\n1. Estimating pit loss per circuit (FIXED delta method)...")
    pit_loss_df = estimate_pit_loss_detailed()
    print(pit_loss_df[['circuit', 'pit_loss_best', 'pit_loss_se_best', 'pit_median', 'delta_median']].to_string(index=False))
    
    # 2. SC/VSC events
    print("\n2. Extracting SC/VSC periods (cleaned)...")
    sc_periods = extract_sc_vsc_events()
    print(f"Found {len(sc_periods)} SC/VSC/RF periods")
    if not sc_periods.empty:
        print(sc_periods['type'].value_counts())
    
    # 3. Fit SC/VSC model
    print("\n3. Fitting SC/VSC process model...")
    con = get_connection()
    total_races = con.execute("SELECT COUNT(DISTINCT session_key) FROM sessions WHERE session_name IN ('Race', 'Sprint')").fetchone()[0]
    total_laps = con.execute("SELECT SUM(lap_end - lap_start + 1) FROM stints").fetchone()[0] or 0
    con.close()
    
    sc_model = fit_sc_model(sc_periods, total_races, total_laps)
    print(f"SC rate: {sc_model['sc_rate_per_lap']:.6f} per lap ({sc_model['sc_count']} events)")
    print(f"VSC rate: {sc_model['vsc_rate_per_lap']:.6f} per lap ({sc_model['vsc_count']} events)")
    print(f"RF rate: {sc_model['rf_rate_per_lap']:.6f} per lap ({sc_model['rf_count']} events)")
    print(f"SC mean duration: {sc_model['sc_mean_duration']:.1f} laps")
    print(f"VSC mean duration: {sc_model['vsc_mean_duration']:.1f} laps")
    print(f"RF mean duration: {sc_model['rf_mean_duration']:.1f} laps")
    
    # 4. SC effect on lap times
    print("\n4. Estimating SC/VSC effect on lap times (from RAW laps)...")
    sc_effect = sc_effect_on_lap_times()
    print(f"SC slowdown: {sc_effect['sc_slowdown']:.2f}s")
    print(f"VSC slowdown: {sc_effect['vsc_slowdown']:.2f}s")
    print(f"Normal median lap: {sc_effect['normal_median']:.2f}s")
    
    # 5. Circuit-specific models
    print("\n5. Circuit-specific models...")
    circuit_models = fit_circuit_specific_models(pit_loss_df)
    print(f"Circuit models: {len(circuit_models)} circuits")
    print(circuit_models[['circuit', 'pit_loss_best', 'sc_rate_per_lap', 'vsc_rate_per_lap', 'total_laps']].to_string(index=False))
    
    # Save all results
    save_pit_sc_results(pit_loss_df, sc_model, sc_effect, circuit_models)
    print("\n✅ Phase 6 complete. Check pit_loss_model, sc_vsc_model, circuit_sc_vsc_model tables.")


if __name__ == "__main__":
    np.random.seed(42)
    main()