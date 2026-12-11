#!/usr/bin/env python
"""
Phase 3: Baseline Models Rebuild
Drop garbage tables, recreate with validation, re-run baseline models
"""
import sqlite3
import pandas as pd
import numpy as np
from pathlib import Path
from sklearn.linear_model import HuberRegressor
from typing import List, Dict
import warnings
warnings.filterwarnings('ignore')

from f1_strategy.paths import DB_PATH

def get_connection():
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    return con

def drop_garbage_tables():
    """Drop all model tables to start fresh"""
    con = get_connection()
    tables_to_drop = [
        'tyre_model_fits',
        'baseline_models', 
        'mixed_effects_final',
        'survival_results',
        'walkforward_results',
        'sim_results',
        'sim_summary'
    ]
    for table in tables_to_drop:
        con.execute(f"DROP TABLE IF EXISTS {table}")
    con.commit()
    con.close()
    print("Dropped all garbage model tables")

def create_validated_tables():
    """Create model tables with proper validation constraints"""
    con = get_connection()
    
    # Force recreate tyre_model_fits with relaxed constraints
    con.execute("DROP TABLE IF EXISTS tyre_model_fits")
    con.execute("""
        CREATE TABLE tyre_model_fits (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            session_key INTEGER,
            driver_number INTEGER,
            stint_number INTEGER,
            compound TEXT,
            tyre_age_at_start INTEGER,
            fuel_effect REAL,
            track_evo_effect REAL,
            n_laps INTEGER CHECK (n_laps >= 15),
            slope REAL CHECK (slope > -0.50 AND slope < 5.00),
            intercept REAL CHECK (intercept > 60 AND intercept < 120),
            slope_se REAL,
            intercept_se REAL,
            r2 REAL CHECK (r2 >= -1.0 AND r2 <= 1.0),
            model_type TEXT,
            created_at TEXT DEFAULT (datetime('now')),
            UNIQUE(session_key, driver_number, stint_number, fuel_effect, track_evo_effect, model_type)
        )
    """)
    
    # baseline_models with validation
    con.execute("""
        CREATE TABLE IF NOT EXISTS baseline_models (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            session_key INTEGER,
            driver_number INTEGER,
            stint_number INTEGER,
            compound TEXT,
            baseline_type TEXT,
            fuel_effect REAL,
            track_evo_effect REAL,
            slope REAL,
            intercept REAL,
            n_laps INTEGER,
            created_at TEXT DEFAULT (datetime('now'))
        )
    """)
    
    # mixed_effects_final with validation
    con.execute("""
        CREATE TABLE IF NOT EXISTS mixed_effects_final (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            param_name TEXT,
            param_value REAL,
            param_se REAL,
            model_type TEXT,
            fuel_effect REAL,
            track_evo_effect REAL,
            n_obs INTEGER,
            aic REAL,
            bic REAL,
            created_at TEXT DEFAULT (datetime('now'))
        )
    """)
    
    # survival_results with validation
    con.execute("""
        CREATE TABLE IF NOT EXISTS survival_results (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            compound TEXT,
            n_stints INTEGER,
            median_slope REAL,
            obs_median_stint REAL,
            econ_life_pitloss REAL,
            fixed_life_8s REAL,
            fixed_life_10s REAL,
            fixed_life_12s REAL,
            weibull_shape REAL,
            weibull_scale REAL,
            km_median REAL,
            fuel_effect REAL,
            track_evo_effect REAL,
            created_at TEXT DEFAULT (datetime('now'))
        )
    """)
    
    # walkforward_results
    con.execute("""
        CREATE TABLE IF NOT EXISTS walkforward_results (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            race TEXT,
            variant TEXT,
            status TEXT,
            mae REAL,
            rmse REAL,
            n_train INTEGER,
            n_test INTEGER,
            created_at TEXT DEFAULT (datetime('now'))
        )
    """)
    
    con.commit()
    con.close()
    print("Created validated model tables")

def ols_fit(x: np.ndarray, y: np.ndarray) -> Dict:
    """Simple OLS with analytical standard errors."""
    if len(x) < 3:
        return {'slope': np.nan, 'intercept': np.nan, 'slope_se': np.nan, 
                'intercept_se': np.nan, 'r2': np.nan, 'n': len(x)}
    
    X = np.vstack([x, np.ones(len(x))]).T
    coeffs, residuals, rank, s = np.linalg.lstsq(X, y, rcond=None)
    slope, intercept = coeffs[0], coeffs[1]
    
    y_pred = slope * x + intercept
    mse = np.sum((y - y_pred) ** 2) / (len(x) - 2)
    x_var = np.sum((x - np.mean(x)) ** 2)
    slope_se = np.sqrt(mse / x_var) if x_var > 0 else np.nan
    intercept_se = np.sqrt(mse * (1/len(x) + np.mean(x)**2 / x_var)) if x_var > 0 else np.nan
    
    ss_res = np.sum((y - y_pred) ** 2)
    ss_tot = np.sum((y - np.mean(y)) ** 2)
    r2 = 1 - ss_res / ss_tot if ss_tot > 0 else np.nan
    
    return {
        'slope': float(slope), 'intercept': float(intercept),
        'slope_se': float(slope_se) if not np.isnan(slope_se) else None,
        'intercept_se': float(intercept_se) if not np.isnan(intercept_se) else None,
        'r2': float(r2) if not np.isnan(r2) else None,
        'n': int(len(x))
    }

def robust_fit(x: np.ndarray, y: np.ndarray) -> Dict:
    """Huber regression with analytical-approx SE (no bootstrap for speed)."""
    if len(x) < 3:
        return {'slope': np.nan, 'intercept': np.nan, 'slope_se': np.nan, 
                'intercept_se': np.nan, 'r2': np.nan, 'n': len(x)}
    
    X = x.reshape(-1, 1)
    huber = HuberRegressor(epsilon=1.35, max_iter=1000, alpha=0.0)  # alpha=0 = no penalty
    huber.fit(X, y)
    
    slope = huber.coef_[0]
    intercept = huber.intercept_
    y_pred = huber.predict(X)
    
    # Approximate SE using residual scale
    residuals = y - y_pred
    scale = 1.4826 * np.median(np.abs(residuals - np.median(residuals)))  # MAD
    x_var = np.sum((x - np.mean(x)) ** 2)
    slope_se = scale / np.sqrt(x_var) if x_var > 0 else np.nan
    intercept_se = scale * np.sqrt(1/len(x) + np.mean(x)**2 / x_var) if x_var > 0 else np.nan
    
    ss_res = np.sum(residuals ** 2)
    ss_tot = np.sum((y - np.mean(y)) ** 2)
    r2 = 1 - ss_res / ss_tot if ss_tot > 0 else np.nan
    
    return {
        'slope': float(slope), 'intercept': float(intercept),
        'slope_se': float(slope_se), 'intercept_se': float(intercept_se),
        'r2': float(r2), 'n': int(len(x))
    }

def compute_baselines(clean_laps: pd.DataFrame):
    """Compute three baselines from prompt Section 7."""
    # Baseline (a): Constant pace per stint
    const_pace = clean_laps.groupby(['session_key', 'driver_number', 'stint_number']).agg(
        baseline_a=('corrected_lap_time', 'median'),
        n_laps=('corrected_lap_time', 'count'),
        compound=('compound', 'first')
    ).reset_index()
    
    # Baseline (b): Per-compound linear pooled (using robust Huber for consistency with per-stint)
    compound_models = {}
    for compound, group in clean_laps.groupby('compound'):
        if len(group) < 10:
            continue
        fit = robust_fit(group['tyre_age'].values, group['corrected_lap_time'].values)
        compound_models[compound] = fit
    
    # Baseline (c): Recent-laps average (last 3 laps per stint) - vectorized
    sorted_laps = clean_laps.sort_values(['session_key', 'driver_number', 'stint_number', 'tyre_age'], ascending=False)
    recent_3 = sorted_laps.groupby(['session_key', 'driver_number', 'stint_number']).head(3)
    recent_avg = recent_3.groupby(['session_key', 'driver_number', 'stint_number'])['corrected_lap_time'].mean().reset_index()
    recent_avg.columns = ['session_key', 'driver_number', 'stint_number', 'baseline_c']
    
    return const_pace, compound_models, recent_avg

def fit_stint_models(clean_laps: pd.DataFrame, fuel_effect: float, track_evo_effect: float) -> List[Dict]:
    """Fit per-stint robust linear model."""
    results = []
    
    grouped = clean_laps.groupby(['session_key', 'driver_number', 'stint_number'])
    
    for (session_key, driver_number, stint_number), group in grouped:
        if len(group) < 15:
            continue
        
        x = group['tyre_age'].values
        y = group['corrected_lap_time'].values
        
        mask = ~np.isnan(x) & ~np.isnan(y)
        x = x[mask]
        y = y[mask]
        
        if len(x) < 15:
            continue
        
        compound = group['compound'].iloc[0]
        tyre_age_start = group['tyre_age_at_start'].iloc[0]
        
        fit = robust_fit(x, y)
        
        results.append({
            'session_key': session_key,
            'driver_number': driver_number,
            'stint_number': stint_number,
            'compound': compound,
            'tyre_age_at_start': int(tyre_age_start),
            'fuel_effect': fuel_effect,
            'track_evo_effect': track_evo_effect,
            'n_laps': fit['n'],
            'slope': fit['slope'],
            'intercept': fit['intercept'],
            'slope_se': fit['slope_se'],
            'intercept_se': fit['intercept_se'],
            'r2': fit['r2'],
            'model_type': 'robust_huber'
        })
    
    return results

def save_model_fits(results: List[Dict]):
    con = get_connection()
    for r in results:
        con.execute("""
            INSERT OR REPLACE INTO tyre_model_fits
            (session_key, driver_number, stint_number, compound, tyre_age_at_start,
             fuel_effect, track_evo_effect, n_laps, slope, intercept, slope_se, intercept_se, r2, model_type)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (r['session_key'], r['driver_number'], r['stint_number'], r['compound'],
              r['tyre_age_at_start'], r['fuel_effect'], r['track_evo_effect'],
              r['n_laps'], r['slope'], r['intercept'], r['slope_se'], r['intercept_se'],
              r['r2'], r['model_type']))
    con.commit()
    con.close()

def save_baselines(const_pace: pd.DataFrame, compound_models: Dict, recent_avg: pd.DataFrame):
    con = get_connection()
    
    # Constant pace
    for _, row in const_pace.iterrows():
        con.execute("""
            INSERT OR IGNORE INTO baseline_models
            (session_key, driver_number, stint_number, compound, baseline_type, 
             fuel_effect, track_evo_effect, intercept, n_laps)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (row['session_key'], row['driver_number'], row['stint_number'],
              row['compound'], 'constant_pace', 0.035, 0.015,
              row['baseline_a'], row['n_laps']))
    
    # Compound pooled
    for compound, fit in compound_models.items():
        if not np.isnan(fit['slope']):
            con.execute("""
                INSERT OR IGNORE INTO baseline_models
                (session_key, driver_number, stint_number, compound, baseline_type,
                 fuel_effect, track_evo_effect, slope, intercept, n_laps)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (0, 0, 0, compound, 'compound_pooled', 0.035, 0.015,
                  fit['slope'], fit['intercept'], fit['n']))
    
    # Recent 3 laps
    for _, row in recent_avg.iterrows():
        con.execute("""
            INSERT OR IGNORE INTO baseline_models
            (session_key, driver_number, stint_number, compound, baseline_type,
             fuel_effect, track_evo_effect, intercept, n_laps)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (row['session_key'], row['driver_number'], row['stint_number'],
              'UNKNOWN', 'recent_3_laps', 0.035, 0.015,
              row['baseline_c'], 3))
    
    con.commit()
    con.close()

def get_connection():
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    return con

def load_clean_laps() -> pd.DataFrame:
    con = get_connection()
    clean_laps = pd.read_sql("""
        SELECT * FROM clean_laps
        WHERE corrected_lap_time IS NOT NULL
    """, con)
    con.close()
    return clean_laps

def main():
    np.random.seed(42)
    
    print("=" * 60)
    print("Phase 3: Baseline Models Rebuild")
    print("=" * 60)
    
    # Step 1: Drop garbage tables
    print("\n1. Dropping garbage tables...")
    drop_garbage_tables()
    
    # Step 2: Create validated tables
    print("\n2. Creating validated tables...")
    create_validated_tables()
    
    # Step 3: Load clean laps
    print("\n3. Loading clean laps...")
    clean_laps = load_clean_laps()
    print(f"Loaded {len(clean_laps)} clean laps, {clean_laps['session_key'].nunique()} sessions")
    
    # Step 4: Compute baselines
    print("\n4. Computing baselines...")
    const_pace, compound_models, recent_avg = compute_baselines(clean_laps)
    print(f"  Constant pace: {len(const_pace)} stints")
    print(f"  Compound pooled: {len(compound_models)} compounds")
    print(f"  Recent 3 laps: {len(recent_avg)} stints")
    save_baselines(const_pace, compound_models, recent_avg)
    print("  Baselines saved.")
    
    # Step 5: Per-stint models across sensitivity grid
    print("\n5. Fitting per-stint models across sensitivity grid...")
    # Use midpoint values for fuel/track effects
    fuel_effect = 0.035
    track_evo_effect = 0.015
    
    total_fits = 0
    results = fit_stint_models(clean_laps, fuel_effect, track_evo_effect)
    save_model_fits(results)
    total_fits += len(results)
    print(f"  Fitted {len(results)} stint models (fuel={fuel_effect}, track={track_evo_effect})")
    
    # Step 6: Compound pooled baseline results
    print("\n6. Compound pooled models:")
    for compound, fit in compound_models.items():
        if not np.isnan(fit['slope']):
            print(f"  {compound}: slope={fit['slope']:.6f}, intercept={fit['intercept']:.3f}, n={fit['n']}")
    
    print(f"\nTotal stint models fitted: {total_fits}")
    print("\n✅ Phase 3 complete. Check tyre_model_fits and baseline_models tables.")

if __name__ == "__main__":
    main()