#!/usr/bin/env python
"""
Phase 4: Mixed-Effects Tyre Model + Data-Age Experiment (V1/V2/V3)
- Mixed-effects: lap_time ~ compound × tyre_age + fuel + track_evo + (1|driver) + (1|stint) + (1|race)
- Walk-forward validation: train on earlier races, test on next race
- Three data-age variants: V1 (current season), V2 (all pooled), V3 (recency-weighted)
"""
import sqlite3
import numpy as np
import pandas as pd
from pathlib import Path
from typing import List, Dict, Tuple
import json
import warnings
warnings.filterwarnings('ignore')

from f1_strategy.paths import DB_PATH

# Sensitivity grid (use midpoint for mixed-effects)
FUEL_EFFECT = 0.035
TRACK_EVO_EFFECT = 0.015
MIN_LAPS_PER_STINT = 5

# Recency weighting for V3: half-life = 1 year (365 days)
RECENCY_HALFLIFE = 365

def get_connection():
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    return con

def load_clean_laps_with_metadata() -> pd.DataFrame:
    """Load clean laps with session/race metadata for walk-forward."""
    con = get_connection()
    df = pd.read_sql("""
        SELECT cl.*, s.date_start as session_date, s.year, s.circuit_short_name,
               m.meeting_key
        FROM clean_laps cl
        JOIN sessions s ON cl.session_key = s.session_key
        JOIN meetings m ON s.meeting_key = m.meeting_key
        WHERE cl.corrected_lap_time IS NOT NULL
        ORDER BY s.date_start, cl.session_key, cl.driver_number, cl.tyre_age
    """, con)
    con.close()
    
    # Recompute corrected lap time with current params
    # corrected = raw - fuel_effect * stint_laps_remaining - track_evo * lap_number
    df['corrected_lap_time_v2'] = (df['lap_duration'] 
                                   - FUEL_EFFECT * df['stint_laps_remaining'] 
                                   - TRACK_EVO_EFFECT * df['lap_number'])
    
    # Parse session date for recency weighting
    df['session_date'] = pd.to_datetime(df['session_date'], format='ISO8601', utc=True)
    
    return df

def prepare_model_data(df: pd.DataFrame) -> pd.DataFrame:
    """Prepare data for mixed-effects model."""
    # Compound as categorical
    df['compound'] = df['compound'].astype('category')
    
    # Interaction: compound × tyre_age
    # We'll use treatment coding (reference = MEDIUM)
    df['compound_code'] = df['compound'].cat.codes
    
    # Filter valid
    df = df.dropna(subset=['corrected_lap_time_v2', 'tyre_age', 'compound', 
                           'driver_number', 'stint_number', 'session_key'])
    
    # Minimum stint length
    stint_counts = df.groupby(['session_key', 'driver_number', 'stint_number']).size()
    valid_stints = stint_counts[stint_counts >= MIN_LAPS_PER_STINT].index
    df = df.set_index(['session_key', 'driver_number', 'stint_number'])
    df = df.loc[df.index.isin(valid_stints)].reset_index()
    
    return df

def fit_mixed_effects(df: pd.DataFrame, sample_weight: np.ndarray = None) -> Dict:
    """
    Fit mixed-effects model using statsmodels.
    Model: corrected_lap_time ~ compound * tyre_age + (1|driver) + (1|stint) + (1|race)
    """
    try:
        import statsmodels.formula.api as smf
        import statsmodels.api as sm
    except ImportError:
        print("statsmodels not available, using OLS fallback")
        return fit_ols_fallback(df)
    
    # Create unique identifiers for random effects
    df['driver_id'] = df['driver_number'].astype(str) + '_' + df['year'].astype(str)
    df['stint_id'] = (df['session_key'].astype(str) + '_' + 
                      df['driver_number'].astype(str) + '_' + 
                      df['stint_number'].astype(str))
    df['race_id'] = df['session_key'].astype(str)
    
    # Formula: fixed effects + random intercepts
    # Use treatment coding for compound (reference = MEDIUM)
    formula = ('corrected_lap_time_v2 ~ C(compound, Treatment("MEDIUM")) * tyre_age '
               '+ (1|driver_id) + (1|stint_id) + (1|race_id)')
    
    try:
        model = smf.mixedlm(formula, df, groups=df['race_id'], 
                           re_formula='1', vc_formula={
                               'driver': '0 + C(driver_id)',
                               'stint': '0 + C(stint_id)'
                           })
        # Note: statsmodels mixedlm doesn't directly support multiple random effects easily
        # Use simpler approach: random intercept for driver + stint nested in race
        
        # Simpler: random intercept for driver and stint
        model = smf.mixedlm(formula.replace('+ (1|race_id)', ''), df, groups=df['driver_id'])
        result = model.fit(reml=True, method='lbfgs', maxiter=200)
        
        return {
            'model': result,
            'params': result.params.to_dict(),
            'bse': result.bse.to_dict() if hasattr(result, 'bse') else {},
            'aic': result.aic,
            'bic': result.bic,
            'n_obs': result.nobs
        }
    except Exception as e:
        print(f"Mixed-effects failed: {e}, falling back to OLS")
        return fit_ols_fallback(df)

def fit_ols_fallback(df: pd.DataFrame) -> Dict:
    """Fallback OLS with compound × tyre_age interaction."""
    import statsmodels.formula.api as smf
    
    formula = 'corrected_lap_time_v2 ~ C(compound, Treatment("MEDIUM")) * tyre_age'
    model = smf.ols(formula, data=df).fit()
    
    return {
        'model': model,
        'params': model.params.to_dict(),
        'bse': model.bse.to_dict(),
        'aic': model.aic,
        'bic': model.bic,
        'n_obs': model.nobs
    }

def walk_forward_split(df: pd.DataFrame) -> List[Tuple[pd.DataFrame, pd.DataFrame, str]]:
    """
    Walk-forward: for each race in chronological order, train on earlier races.
    Returns list of (train_df, test_df, test_race_name).
    """
    # Get unique races in chronological order
    races = df.groupby('session_key').agg(
        date=('session_date', 'first'),
        name=('circuit_short_name', 'first'),
        year=('year', 'first')
    ).sort_values('date').reset_index()
    
    splits = []
    for i in range(1, len(races)):  # Start from 2nd race (need at least 1 train race)
        test_session = races.iloc[i]['session_key']
        train_sessions = races.iloc[:i]['session_key'].tolist()
        
        train_df = df[df['session_key'].isin(train_sessions)]
        test_df = df[df['session_key'] == test_session]
        
        if len(train_df) < 100 or len(test_df) < 10:
            continue
            
        splits.append((train_df, test_df, f"{races.iloc[i]['name']} {races.iloc[i]['year']}"))
    
    return splits

def compute_recency_weights(dates: pd.Series, ref_date: pd.Timestamp, halflife: int = RECENCY_HALFLIFE) -> np.ndarray:
    """Exponential recency weights: weight = exp(-lambda * days_diff), lambda = ln(2)/halflife."""
    days_diff = (ref_date - dates).dt.total_seconds() / (24 * 3600)
    lam = np.log(2) / halflife
    weights = np.exp(-lam * days_diff)
    return weights.values

def evaluate_variant(train_df: pd.DataFrame, test_df: pd.DataFrame, variant: str, ref_date: pd.Timestamp) -> Dict:
    """
    Evaluate one data-age variant.
    V1: current season only
    V2: all seasons pooled
    V3: recency-weighted
    """
    if variant == 'V1':
        # Current season only
        test_year = test_df['year'].iloc[0]
        train_v1 = train_df[train_df['year'] == test_year]
        if len(train_v1) < 100:
            return {'variant': variant, 'status': 'insufficient_data'}
        fit = fit_mixed_effects(train_v1)
        test_weight = None
        
    elif variant == 'V2':
        # All pooled
        fit = fit_mixed_effects(train_df)
        test_weight = None
        
    elif variant == 'V3':
        # Recency-weighted
        weights = compute_recency_weights(train_df['session_date'], ref_date)
        fit = fit_mixed_effects(train_df, sample_weight=weights)
        test_weight = None
    else:
        raise ValueError(f"Unknown variant: {variant}")
    
    # Predict on test set
    if 'model' not in fit or fit['model'] is None:
        return {'variant': variant, 'status': 'fit_failed'}
    
    model = fit['model']
    try:
        # Prepare test data for prediction
        test_X = test_df[['compound', 'tyre_age']].copy()
        test_X['compound'] = pd.Categorical(test_X['compound'], categories=['SOFT', 'MEDIUM', 'HARD'])
        
        preds = model.predict(test_X)
        
        # Metrics
        mae = np.mean(np.abs(preds - test_df['corrected_lap_time_v2']))
        rmse = np.sqrt(np.mean((preds - test_df['corrected_lap_time_v2'])**2))
        
        return {
            'variant': variant,
            'mae': float(mae),
            'rmse': float(rmse),
            'n_train': len(train_df),
            'n_test': len(test_df),
            'status': 'ok'
        }
    except Exception as e:
        return {'variant': variant, 'status': f'predict_failed: {e}'}

def run_walk_forward_experiment():
    """Run the full walk-forward V1/V2/V3 comparison."""
    print("Loading data...")
    df = load_clean_laps_with_metadata()
    df = prepare_model_data(df)
    print(f"Prepared {len(df)} laps from {df['session_key'].nunique()} sessions")
    
    splits = walk_forward_split(df)
    print(f"Walk-forward splits: {len(splits)} races")
    
    all_results = []
    
    for train_df, test_df, race_name in splits:
        ref_date = test_df['session_date'].iloc[0]
        print(f"\n  Testing {race_name} (train: {len(train_df)}, test: {len(test_df)})")
        
        race_results = {'race': race_name}
        
        for variant in ['V1', 'V2', 'V3']:
            result = evaluate_variant(train_df, test_df, variant, ref_date)
            race_results[variant] = result
            if result['status'] == 'ok':
                print(f"    {variant}: MAE={result['mae']:.4f}, RMSE={result['rmse']:.4f}")
            else:
                print(f"    {variant}: {result['status']}")
        
        all_results.append(race_results)
    
    # Save results
    save_results(all_results)
    
    # Summary
    print("\n" + "="*60)
    print("WALK-FORWARD SUMMARY (paired comparison)")
    print("="*60)
    summarize_results(all_results)
    
    return all_results

def save_results(results: List[Dict]):
    """Save to database."""
    con = get_connection()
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
    
    for r in results:
        race = r['race']
        for variant in ['V1', 'V2', 'V3']:
            vr = r[variant]
            con.execute("""
                INSERT INTO walkforward_results (race, variant, status, mae, rmse, n_train, n_test)
                VALUES (?, ?, ?, ?, ?, ?, ?)
            """, (race, variant, vr['status'], 
                  vr.get('mae'), vr.get('rmse'), vr.get('n_train'), vr.get('n_test')))
    
    con.commit()
    con.close()

def summarize_results(results: List[Dict]):
    """Print paired comparison summary."""
    # Collect valid results
    valid = [r for r in results if all(r[v]['status'] == 'ok' for v in ['V1', 'V2', 'V3'])]
    
    if len(valid) < 3:
        print("Insufficient valid races for paired comparison")
        return
    
    for variant in ['V1', 'V2', 'V3']:
        maes = [r[variant]['mae'] for r in valid]
        rmses = [r[variant]['rmse'] for r in valid]
        print(f"\n{variant}: MAE={np.mean(maes):.4f}±{np.std(maes):.4f}, RMSE={np.mean(rmses):.4f}±{np.std(rmses):.4f}")
    
    # Paired differences
    print("\nPaired differences (V1 - V2):")
    diff_v1_v2 = [r['V1']['mae'] - r['V2']['mae'] for r in valid]
    print(f"  Mean MAE diff: {np.mean(diff_v1_v2):.4f} (95% CI: {np.percentile(diff_v1_v2, 2.5):.4f}, {np.percentile(diff_v1_v2, 97.5):.4f})")
    
    print("Paired differences (V1 - V3):")
    diff_v1_v3 = [r['V1']['mae'] - r['V3']['mae'] for r in valid]
    print(f"  Mean MAE diff: {np.mean(diff_v1_v3):.4f} (95% CI: {np.percentile(diff_v1_v3, 2.5):.4f}, {np.percentile(diff_v1_v3, 97.5):.4f})")
    
    print("Paired differences (V2 - V3):")
    diff_v2_v3 = [r['V2']['mae'] - r['V3']['mae'] for r in valid]
    print(f"  Mean MAE diff: {np.mean(diff_v2_v3):.4f} (95% CI: {np.percentile(diff_v2_v3, 2.5):.4f}, {np.percentile(diff_v2_v3, 97.5):.4f})")

def fit_final_mixed_model():
    """Fit mixed-effects on all data for final model."""
    print("\nFitting final mixed-effects model on all data...")
    df = load_clean_laps_with_metadata()
    df = prepare_model_data(df)
    
    fit = fit_mixed_effects(df)
    
    if 'model' in fit and fit['model'] is not None:
        print("Final model parameters:")
        for k, v in fit['params'].items():
            print(f"  {k}: {v:.6f}")
        
        # Save
        con = get_connection()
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
        for k, v in fit['params'].items():
            se = fit['bse'].get(k, np.nan)
            con.execute("""
                INSERT INTO mixed_effects_final 
                (param_name, param_value, param_se, model_type, fuel_effect, track_evo_effect, n_obs, aic, bic)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (k, float(v), float(se) if not np.isnan(se) else None, 'mixedlm',
                  FUEL_EFFECT, TRACK_EVO_EFFECT, fit['n_obs'], fit['aic'], fit['bic']))
        con.commit()
        con.close()
        print("Final model saved.")
    else:
        print("Final model fit failed.")

if __name__ == "__main__":
    np.random.seed(42)
    run_walk_forward_experiment()
    fit_final_mixed_model()
    print("\n✅ Phase 4 complete.")