#!/usr/bin/env python
"""
Stage 5: Survival Analysis & Tyre Life - Final Version
"""
import sqlite3
import pandas as pd
import numpy as np
import warnings
warnings.filterwarnings('ignore')

from pathlib import Path
from typing import List, Dict, Tuple, Optional
from scipy.optimize import minimize
from scipy.stats import weibull_min
from scipy.special import gamma
import json

from f1_strategy.paths import DB_PATH

# ─── Configuration ───
MIN_STINT_LAPS = 15
FUEL_EFFECT = 0.050      # s/lap
TRACK_EVO_EFFECT = 0.020  # s/lap
PIT_LOSS_DEFAULT = 23.0  # seconds (median from pit_loss_model)

# Economic tyre life parameters
PIT_LOSS = 23.0  # seconds
FUEL_PENALTY_PER_LAP = 0.050  # s/lap

def bytes_to_int(b: bytes) -> int:
    """Convert 8-byte little-endian bytes to integer."""
    if isinstance(b, bytes):
        return int.from_bytes(b, 'little')
    return int(b)

def get_connection():
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    return con

def load_stint_data() -> pd.DataFrame:
    """Load stint data with degradation slopes from Phase 3."""
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    cur = con.cursor()
    
    # Load tyre_model_fits and decode binary fields
    cur.execute("""
        SELECT 
            session_key, driver_number, stint_number, compound as tmf_compound,
            tyre_age_at_start, fuel_effect, track_evo_effect,
            n_laps, slope, intercept, slope_se, intercept_se, r2, model_type
        FROM tyre_model_fits
        WHERE n_laps >= 15
          AND slope IS NOT NULL
          AND slope > -0.10
          AND slope < 2.00
    """)
    tmf_rows = cur.fetchall()
    
    if not tmf_rows:
        con.close()
        return pd.DataFrame()
    
    # Convert binary fields to integers
    tmf_data = []
    for row in tmf_rows:
        d = dict(row)
        d['session_key'] = int.from_bytes(d['session_key'], 'little') if isinstance(d['session_key'], bytes) else int(d['session_key'])
        d['driver_number'] = int.from_bytes(d['driver_number'], 'little') if isinstance(d['driver_number'], bytes) else int(d['driver_number'])
        d['stint_number'] = int.from_bytes(d['stint_number'], 'little') if isinstance(d['stint_number'], bytes) else int(d['stint_number'])
        d['tmf_compound'] = d['compound']
        d['tyre_age_at_start'] = d['tyre_age_at_start']
        d['fuel_effect'] = d['fuel_effect']
        d['track_evo_effect'] = d['track_evo_effect']
        d['n_laps'] = d['n_laps']
        d['slope'] = d['slope']
        d['intercept'] = d['intercept']
        d['slope_se'] = d['slope_se']
        d['intercept_se'] = d['intercept_se']
        d['r2'] = d['r2']
        d['model_type'] = d['model_type']
        tmf_data.append(d)
    
    tmf_df = pd.DataFrame(tmf_data)
    print(f"Loaded {len(tmf_df)} tyre_model_fits records")
    
    # Load stints data
    con = sqlite3.connect(DB_PATH)
    stints_df = pd.read_sql("""
        SELECT session_key, driver_number, stint_number, compound,
               lap_start, lap_end, tyre_age_at_start
        FROM stints
    """, con)
    con.close()
    
    stints_df['stint_number'] = stints_df['stint_number'].astype(int)
    stints_df['driver_number'] = stints_df['driver_number'].astype(int)
    stints_df['session_key'] = stints_df['session_key'].astype(int)
    stints_df['stint_length'] = stints_df['lap_end'] - stints_df['lap_start'] + 1
    
    # Merge
    merged = tmf_df.merge(
        stints_df,
        on=['session_key', 'driver_number', 'stint_number'],
        how='inner'
    )
    
    # Use compound from stints table (more reliable)
    compound_col = 'compound_y' if 'compound_y' in merged.columns else ('compound_x' if 'compound_x' in merged.columns else 'compound')
    merged['compound'] = merged[compound_col]
    tyre_age_col = 'tyre_age_at_start_y' if 'tyre_age_at_start_y' in merged.columns else 'tyre_age_at_start_x'
    merged['tyre_age_at_start'] = merged[tyre_age_col]
    merged['stint_length'] = merged['lap_end'] - merged['lap_start'] + 1
    
    # Add session info
    con = sqlite3.connect(DB_PATH)
    sessions_df = pd.read_sql("""
        SELECT session_key, year, circuit_short_name, session_name
        FROM sessions
    """, con)
    con.close()
    
    merged = merged.merge(sessions_df, on='session_key', how='left')
    
    print(f"Loaded {len(merged)} stints with degradation slopes")
    print(f"Compound distribution: {merged['compound'].value_counts().to_dict()}")
    print(f"Stint lengths: min={merged['stint_length'].min()}, max={merged['stint_length'].max()}, mean={merged['stint_length'].mean():.1f}")
    print(f"Slopes: min={merged['slope'].min():.6f}, max={merged['slope'].max():.6f}, mean={merged['slope'].mean():.6f}")
    
    return merged

def load_pit_loss_data() -> pd.DataFrame:
    """Load pit loss estimates per circuit."""
    con = sqlite3.connect(DB_PATH)
    df = pd.read_sql("""
        SELECT circuit, pit_loss_best
        FROM pit_loss_model
    """, con)
    con.close()
    return df

def load_sc_vsc_data() -> pd.DataFrame:
    """Load SC/VSC model parameters."""
    con = sqlite3.connect(DB_PATH)
    df = pd.read_sql("SELECT * FROM sc_vsc_model", con)
    con.close()
    return df

def weibull_aft_loglik(params: np.ndarray, T: np.ndarray, E: np.ndarray, X: np.ndarray) -> float:
    """
    Weibull AFT log-likelihood with right censoring.
    """
    log_shape = params[0]
    log_scale = params[1]
    beta = params[2:]
    
    shape = np.exp(log_shape)
    scale = np.exp(log_scale)
    
    linear_pred = X @ beta
    scale_i = scale * np.exp(-linear_pred)
    
    z = T / scale_i
    log_f = np.log(shape) - shape * np.log(scale_i) + (shape - 1) * np.log(T) - z**shape
    log_S = -z**shape
    
    ll = np.sum(E * log_f + (1 - E) * log_S)
    return -ll

def fit_weibull_aft(durations: np.ndarray, censored: np.ndarray, X: np.ndarray) -> Dict:
    """Fit Weibull AFT model with right censoring using MLE."""
    def neg_loglik(params):
        return weibull_aft_loglik(params, durations, censored, X)
    
    init_params = np.zeros(2 + X.shape[1])
    init_params[0] = 0.0  # log_shape
    init_params[1] = np.log(np.median(durations))  # log_scale
    
    bounds = [(-3, 3), (-10, 10)] + [(-10, 10)] * X.shape[1]
    
    result = minimize(
        lambda p: weibull_aft_loglik(p, durations, censored, X),
        init_params,
        bounds=[(-3, 3), (-10, 10)] + [(-10, 10)] * X.shape[1],
        method='L-BFGS-B',
        options={'maxiter': 1000}
    )
    
    if result.success:
        log_shape = result.x[0]
        log_scale = result.x[1]
        beta = result.x[2:]
        return {
            'shape': np.exp(log_shape),
            'scale': np.exp(log_scale),
            'beta': beta,
            'loglik': -result.fun,
            'success': True
        }
    return {'success': False, 'message': result.message}

def fit_survival_models(df: pd.DataFrame) -> List[Dict]:
    """Fit survival models per compound."""
    results = []
    
    # Load pit loss data for economic life calculation
    con = sqlite3.connect(DB_PATH)
    pit_loss_df = pd.read_sql("SELECT pit_loss_best FROM pit_loss_model", con)
    con.close()
    median_pit_loss = pit_loss_df['pit_loss_best'].median() if not pit_loss_df.empty else 23.0
    
    for compound in ['SOFT', 'MEDIUM', 'HARD']:
        cdf = df[df['compound'] == compound].copy()
        if len(cdf) < 20:
            print(f"  {compound}: insufficient data ({len(cdf)} stints)")
            continue
        
        stint_lengths = cdf['stint_length'].values
        censored = np.ones(len(cdf), dtype=int)  # All right-censored
        
        # Covariates: tyre_age_at_start and intercept
        X = np.column_stack([
            cdf['tyre_age_at_start'].values,
            np.ones(len(cdf))
        ])
        
        # Fit Weibull AFT
        result = fit_weibull_aft(stint_lengths, censored, X)
        
        median_slope = cdf['slope'].median()
        econ_life = median_pit_loss / median_slope if median_slope > 0 else np.inf
        fixed_10 = 10.0 / median_slope if median_slope > 0 else np.inf
        fixed_8 = 8.0 / median_slope if median_slope > 0 else np.inf
        fixed_12 = 12.0 / median_slope if median_slope > 0 else np.inf
        
        obs_median = np.median(cdf['stint_length'])
        
        # Kaplan-Meier median
        km_median = np.inf
        if len(cdf) > 0:
            sorted_lengths = np.sort(cdf['stint_length'].values)
            km_median = sorted_lengths[len(sorted_lengths)//2]
        
        result = {
            'compound': compound,
            'n_stints': len(cdf),
            'median_slope': median_slope,
            'obs_median_stint': float(obs_median),
            'econ_life_pitloss': float(econ_life) if np.isfinite(econ_life) else np.inf,
            'fixed_life_8s': float(fixed_8) if np.isfinite(fixed_8) else np.inf,
            'fixed_life_10s': float(fixed_10) if np.isfinite(fixed_10) else np.inf,
            'fixed_life_12s': float(fixed_12) if np.isfinite(fixed_12) else np.inf,
            'weibull_shape': result.get('shape'),
            'weibull_scale': result.get('scale'),
            'km_median': float(km_median) if np.isfinite(km_median) else np.inf
        }
        
        # Fit Weibull AFT
        result = fit_weibull_aft(stint_lengths, censored, X)
        
        if result.get('success'):
            result.update({
                'compound': compound,
                'n_stints': len(cdf),
                'median_slope': median_slope,
                'obs_median_stint': float(obs_median),
                'econ_life_pitloss': float(econ_life) if np.isfinite(econ_life) else np.inf,
                'fixed_life_8s': float(fixed_8) if np.isfinite(fixed_8) else np.inf,
                'fixed_life_10s': float(fixed_10) if np.isfinite(fixed_10) else np.inf,
                'fixed_life_12s': float(fixed_12) if np.isfinite(fixed_12) else np.inf,
                'weibull_shape': result.get('shape'),
                'weibull_scale': result.get('scale'),
                'km_median': float(km_median) if np.isfinite(km_median) else np.inf
            })
            
            print(f"  {compound}: n={len(cdf)}, median_slope={median_slope:.4f}, "
                  f"obs_median={obs_median:.1f}, econ_life={econ_life:.1f}, "
                  f"fixed_10s={fixed_10:.1f}")
            
            results.append({
                'compound': compound,
                'n_stints': len(cdf),
                'median_slope': median_slope,
                'obs_median_stint': float(obs_median),
                'econ_life_pitloss': float(econ_life) if np.isfinite(econ_life) else np.inf,
                'fixed_life_8s': float(fixed_8) if np.isfinite(fixed_8) else np.inf,
                'fixed_life_10s': float(fixed_10) if np.isfinite(fixed_10) else np.inf,
                'fixed_life_12s': float(fixed_12) if np.isfinite(fixed_12) else np.inf,
                'weibull_shape': result.get('shape'),
                'weibull_scale': result.get('scale'),
                'km_median': float(km_median) if np.isfinite(km_median) else np.inf
            })
        else:
            print(f"  {compound}: Weibull fit failed: {result.get('message', 'Unknown error')}")
    
    return results

def economic_tyre_life(slope: float, pit_loss: float, race_laps: int, current_lap: int) -> float:
    """Economic tyre life: age where marginal degradation cost exceeds pit stop cost."""
    if slope <= 0 or np.isnan(slope):
        return np.inf
    remaining = race_laps - current_lap
    if remaining <= 0:
        return np.inf
    return pit_loss / slope

def fixed_threshold_life(slope: float, threshold: float = 10.0) -> float:
    """Simple alternative: age where cumulative pace loss exceeds threshold."""
    if slope <= 0 or np.isnan(slope):
        return np.inf
    return threshold / slope

def sensitivity_analysis(df: pd.DataFrame, pit_loss_df: pd.DataFrame):
    """Sensitivity: vary fuel/track params and pit loss."""
    print("\nSensitivity Analysis:")
    base_pit_loss = pit_loss_df['pit_loss_best'].median() if not pit_loss_df.empty else 23.0
    
    for pit_mult in [0.8, 1.0, 1.2]:
        pit_loss = base_pit_loss * pit_mult
        for compound in ['SOFT', 'MEDIUM', 'HARD']:
            cdf = df[df['compound'] == compound]
            if len(cdf) < 10:
                continue
            median_slope = cdf['slope'].median()
            if np.isnan(median_slope) or median_slope <= 0:
                continue
            econ_life = economic_tyre_life(median_slope, pit_loss, 70, 1)
            if pit_mult == 1.0 and compound == 'MEDIUM':
                print(f"  Base: pit_loss={pit_loss:.1f}, MEDIUM: slope={median_slope:.4f}, econ_life={econ_life:.1f}")

def save_survival_results(survival_results: List[Dict]):
    """Save to database."""
    con = sqlite3.connect(DB_PATH)
    cur = con.cursor()
    
    cur.execute("""
        CREATE TABLE IF NOT EXISTS survival_results_v2 (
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
    
    for r in survival_results:
        cur.execute("""
            INSERT INTO survival_results_v2
            (compound, n_stints, median_slope, obs_median_stint, econ_life_pitloss,
             fixed_life_8s, fixed_life_10s, fixed_life_12s, weibull_shape, weibull_scale, km_median,
             fuel_effect, track_evo_effect)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (r['compound'], r['n_stints'], r['median_slope'], r['obs_median_stint'],
              r['econ_life_pitloss'], r['fixed_life_8s'], r['fixed_life_10s'], 
              r['fixed_life_12s'], r['weibull_shape'], r['weibull_scale'], r['km_median'],
              0.05, 0.02))
    
    con.commit()
    con.close()

def main():
    print("=" * 60)
    print("Stage 5: Survival Analysis & Tyre Life")
    print("=" * 60)
    
    print("\n1. Loading stint data...")
    df = load_stint_data()
    
    if len(df) == 0:
        print("No stint data available!")
        return
    
    print("\n2. Loading pit loss data...")
    pit_loss_df = load_pit_loss_data()
    print(pit_loss_df.to_string(index=False))
    
    print("\n3. Fitting survival models by compound...")
    survival_results = fit_survival_models(df)
    
    print("\n4. Economic tyre life analysis...")
    econ_df = df.copy()
    econ_df['economic_life'] = np.where(
        econ_df['slope'] > 0,
        econ_df['pit_loss'] / econ_df['slope'],
        np.inf
    )
    econ_df['economic_life'] = np.minimum(econ_df['economic_life'], 70)
    
    for compound in ['SOFT', 'MEDIUM', 'HARD']:
        cdf = econ_df[econ_df['compound'] == compound]
        if len(cdf) > 0:
            finite = cdf[np.isfinite(cdf['economic_life'])]
            if len(finite) > 0:
                median_life = finite['economic_life'].median()
                print(f"  {compound}: median economic life = {median_life:.1f} laps "
                      f"({len(finite)}/{len(cdf)} stints)")
    
    print("\n4. Sensitivity analysis...")
    sensitivity_analysis(df, load_pit_loss_data())
    
    print("\n5. Saving results...")
    save_survival_results(survival_results)
    
    print("\n✅ Stage 5 complete!")

if __name__ == "__main__":
    import sys
    sys.path.insert(0, '.')
    import sqlite3
    import pandas as pd
    import numpy as np
    from scipy.optimize import minimize
    from scipy.stats import weibull_min
    from scipy.special import gamma
    import warnings
    warnings.filterwarnings('ignore')
    
    np.random.seed(42)
    main()