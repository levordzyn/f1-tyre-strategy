#!/usr/bin/env python
"""
Stage 1: Database Forensic Inspection
Inspects database, raw data, and code modules WITHOUT modifying anything.
Produces DATA_QUALITY_REPORT_V2.md
"""
import sqlite3
import pandas as pd
import numpy as np
import json
import os
from pathlib import Path
from datetime import datetime
from typing import Dict, List, Tuple, Any

from f1_strategy.paths import DB_PATH, OPENF1_CACHE_DIR as CACHE_DIR, PROJECT_ROOT

def get_connection():
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    return con

def inspect_database_schema():
    """Inspect all tables, columns, and row counts."""
    con = get_connection()
    cur = con.cursor()
    
    tables = cur.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name").fetchall()
    table_names = [t[0] for t in tables]
    
    schema_info = {}
    for table in table_names:
        # Get column info
        cols = cur.execute(f"PRAGMA table_info({table})").fetchall()
        # Get row count
        cnt = cur.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
        # Get sample rows
        sample = cur.execute(f"SELECT * FROM {table} LIMIT 3").fetchall()
        
        schema_info[table] = {
            'columns': [{'name': c[1], 'type': c[2], 'notnull': c[3], 'pk': c[5]} for c in cols],
            'row_count': cnt,
            'sample': [dict(zip([c[1] for c in cols], row)) for row in sample]
        }
    
    con.close()
    return schema_info

def inspect_stint_boundaries():
    """Deep dive into stint boundary issues."""
    con = get_connection()
    
    # Get all stints with their lap ranges
    stints = pd.read_sql("""
        SELECT session_key, driver_number, stint_number, compound, 
               lap_start, lap_end, tyre_age_at_start,
               (lap_end - lap_start + 1) as stint_length
        FROM stints
        ORDER BY session_key, driver_number, stint_number
    """, con)
    
    # Check for gaps/overlaps between stints
    gaps = []
    for (session_key, driver_number), group in stints.groupby(['session_key', 'driver_number']):
        group = group.sort_values('stint_number')
        for i in range(len(group) - 1):
            current_end = group.iloc[i]['lap_end']
            next_start = group.iloc[i+1]['lap_start']
            if next_start > current_end + 1:
                gaps.append({
                    'session_key': session_key,
                    'driver_number': driver_number,
                    'stint_n': group.iloc[i]['stint_number'],
                    'stint_n_end': current_end,
                    'stint_n1_start': next_start,
                    'gap_size': next_start - current_end - 1,
                    'missing_laps': list(range(current_end + 1, next_start))
                })
            elif next_start <= current_end:
                gaps.append({
                    'session_key': session_key,
                    'driver_number': driver_number,
                    'stint_n': group.iloc[i]['stint_number'],
                    'stint_n_end': current_end,
                    'stint_n1_start': next_start,
                    'overlap_size': current_end - next_start + 1,
                    'type': 'OVERLAP'
                })
    
    # Check laps not assigned to any stint
    all_laps = pd.read_sql("""
        SELECT session_key, driver_number, lap_number, stint_number
        FROM clean_laps
        WHERE stint_number IS NOT NULL
    """, con)
    
    con.close()
    
    return {
        'total_stints': len(stints),
        'stints_with_age_at_start_gt_0': (stints['tyre_age_at_start'] > 0).sum(),
        'gaps': gaps,
        'laps_without_stint': len(all_laps[all_laps['stint_number'].isna()]),
        'stint_number_dtype': str(stints['stint_number'].dtype) if 'stint_number' in stints.columns else 'N/A'
    }

def inspect_sc_vsc_events():
    """Inspect SafetyCar/VSC event extraction."""
    con = get_connection()
    
    # Check race_events categories
    categories = pd.read_sql("""
        SELECT category, flag, COUNT(*) as cnt
        FROM race_events
        GROUP BY category, flag
        ORDER BY cnt DESC
    """, con)
    
    # Check SafetyCar category messages
    sc_messages = pd.read_sql("""
        SELECT message, COUNT(*) as cnt
        FROM race_events
        WHERE category = 'SafetyCar'
        GROUP BY message
        ORDER BY cnt DESC
    """, con)
    
    # Check sc_periods table
    sc_periods = pd.read_sql("SELECT * FROM sc_periods", con)
    
    # Check Flag category for SC/VSC flags
    flag_events = pd.read_sql("""
        SELECT flag, COUNT(*) as cnt
        FROM race_events
        WHERE category = 'Flag'
        GROUP BY flag
        ORDER BY cnt DESC
    """, con)
    
    con.close()
    
    return {
        'categories': categories.to_dict('records'),
        'sc_messages': sc_messages.to_dict('records'),
        'sc_periods_count': len(sc_periods),
        'sc_periods_unclosed': (sc_periods['date_end'].isna()).sum() if 'date_end' in sc_periods.columns else 0,
        'flag_events': flag_events.to_dict('records')
    }

def inspect_pit_stops():
    """Inspect pit stop data quality."""
    con = get_connection()
    
    pits = pd.read_sql("""
        SELECT ps.*, s.circuit_short_name, s.year
        FROM pit_stops ps
        JOIN sessions s ON ps.session_key = s.session_key
        WHERE ps.pit_duration IS NOT NULL
    """, con)
    
    # Check for duplicates
    dup_check = pits.groupby(['session_key', 'driver_number', 'lap_number']).size().reset_index(name='cnt')
    duplicates = dup_check[dup_check['cnt'] > 1]
    
    # Check alignment with stints
    pit_stint_alignment = pd.read_sql("""
        SELECT ps.session_key, ps.driver_number, ps.lap_number as pit_lap,
               st.stint_number, st.lap_start, st.lap_end
        FROM pit_stops ps
        LEFT JOIN stints st 
            ON ps.session_key = st.session_key 
            AND ps.driver_number = st.driver_number
            AND ps.lap_number BETWEEN st.lap_start AND st.lap_end
        WHERE ps.pit_duration IS NOT NULL
        ORDER BY ps.session_key, ps.driver_number, ps.lap_number
    """, con)
    
    con.close()
    
    return {
        'total_pit_stops': len(pits),
        'with_pit_duration': pits['pit_duration'].notna().sum(),
        'with_lane_duration': pits['lane_duration'].notna().sum(),
        'with_stop_duration': pits['stop_duration'].notna().sum(),
        'pit_duration_stats': pits['pit_duration'].describe().to_dict(),
        'duplicates': len(duplicates),
        'pit_stint_alignment': pit_stint_alignment.to_dict('records')[:20],
        'misaligned_pits': (pit_stint_alignment['stint_number'].isna()).sum()
    }

def inspect_fuel_track_correction():
    """Inspect the correction formula and its effects."""
    con = get_connection()
    
    # Sample raw vs corrected lap times
    sample = pd.read_sql("""
        SELECT cl.session_key, cl.driver_number, cl.lap_number, cl.tyre_age,
               cl.lap_duration, cl.corrected_lap_time,
               cl.stint_laps_remaining, cl.stint_number,
               cl.compound, s.year
        FROM clean_laps cl
        JOIN sessions s ON cl.session_key = s.session_key
        WHERE cl.corrected_lap_time IS NOT NULL
        ORDER BY cl.session_key, cl.driver_number, cl.tyre_age
        LIMIT 1000
    """, con)
    
    # Check correction trend with tyre_age
    trends = sample.groupby(['session_key', 'driver_number', 'stint_number']).apply(
        lambda g: pd.Series({
            'n': len(g),
            'raw_trend': np.polyfit(g['tyre_age'], g['lap_duration'], 1)[0] if len(g) > 2 else np.nan,
            'corrected_trend': np.polyfit(g['tyre_age'], g['corrected_lap_time'], 1)[0] if len(g) > 2 else np.nan,
            'compound': g['compound'].iloc[0]
        })
    ).reset_index()
    
    con.close()
    
    return {
        'sample_size': len(sample),
        'corrected_range': [sample['corrected_lap_time'].min(), sample['corrected_lap_time'].max()],
        'raw_range': [sample['lap_duration'].min(), sample['lap_duration'].max()],
        'trends': trends.to_dict('records')[:50]
    }

def inspect_raw_cache():
    """Inspect raw API cache for sample verification."""
    cache_files = list(CACHE_DIR.glob("*.json"))
    
    sample_files = {}
    for f in cache_files[:10]:
        try:
            with open(f) as fh:
                data = json.load(fh)
                sample_files[f.name] = {
                    'rows': len(data) if isinstance(data, list) else 'N/A',
                    'keys': list(data[0].keys()) if data and isinstance(data, list) else []
                }
        except (json.JSONDecodeError, OSError, UnicodeDecodeError):
            sample_files[f.name] = {'error': 'Could not parse'}
    
    return {
        'total_cache_files': len(cache_files),
        'sample': sample_files
    }

def inspect_tyre_age_calculation():
    """Verify tyre_age calculation logic."""
    con = get_connection()
    
    # Check how tyre_age is calculated in clean_laps
    sample = pd.read_sql("""
        SELECT session_key, driver_number, stint_number, compound,
               lap_number, tyre_age, tyre_age_at_start,
               lap_duration, corrected_lap_time
        FROM clean_laps
        WHERE stint_number IS NOT NULL
        ORDER BY session_key, driver_number, stint_number, tyre_age
        LIMIT 5000
    """, con)
    
    # Verify tyre_age = cumcount + tyre_age_at_start
    errors = []
    for (session_key, driver_number, stint_number), group in sample.groupby(['session_key', 'driver_number', 'stint_number']):
        expected = np.arange(1, len(group) + 1) + group['tyre_age_at_start'].iloc[0]
        actual = group['tyre_age'].values
        if not np.allclose(expected, actual, equal_nan=True):
            errors.append({
                'session_key': session_key,
                'driver_number': driver_number,
                'stint_number': stint_number,
                'expected': expected[:5].tolist(),
                'actual': actual[:5].tolist()
            })
    
    # Check for negative or zero tyre_age
    invalid_age = sample[(sample['tyre_age'] <= 0) | sample['tyre_age'].isna()]
    
    con.close()
    
    return {
        'total_laps_checked': len(sample),
        'tyre_age_calculation_errors': len(errors),
        'error_samples': errors[:10],
        'invalid_tyre_age_count': len(invalid_age),
        'tyre_age_at_start_distribution': sample['tyre_age_at_start'].value_counts().to_dict()
    }

def inspect_duplicate_and_missing_records():
    """Check for duplicates and missing records across tables."""
    con = get_connection()
    
    # Check laps duplicates
    lap_dups = pd.read_sql("""
        SELECT session_key, driver_number, lap_number, COUNT(*) as cnt
        FROM laps
        GROUP BY session_key, driver_number, lap_number
        HAVING COUNT(*) > 1
    """, con)
    
    # Check clean_laps duplicates
    clean_dups = pd.read_sql("""
        SELECT session_key, driver_number, lap_number, COUNT(*) as cnt
        FROM clean_laps
        GROUP BY session_key, driver_number, lap_number
        HAVING COUNT(*) > 1
    """, con)
    
    # Check stint duplicates
    stint_dups = pd.read_sql("""
        SELECT session_key, driver_number, stint_number, COUNT(*) as cnt
        FROM stints
        GROUP BY session_key, driver_number, stint_number
        HAVING COUNT(*) > 1
    """, con)
    
    # Check missing laps (laps in stints but not in laps table)
    stint_laps = pd.read_sql("""
        SELECT st.session_key, st.driver_number, st.stint_number, st.lap_start, st.lap_end
        FROM stints st
    """, con)
    
    missing_laps = []
    for _, stint in stint_laps.iterrows():
        laps_in_range = pd.read_sql("""
            SELECT COUNT(*) as cnt FROM laps
            WHERE session_key = ? AND driver_number = ? 
            AND lap_number BETWEEN ? AND ?
        """, con, params=(stint['session_key'], stint['driver_number'], stint['lap_start'], stint['lap_end']))
        expected = stint['lap_end'] - stint['lap_start'] + 1
        actual = laps_in_range['cnt'].iloc[0]
        if actual != expected:
            missing_laps.append({
                'session_key': stint['session_key'],
                'driver_number': stint['driver_number'],
                'stint_number': stint['stint_number'],
                'expected': expected,
                'actual': actual,
                'missing': expected - actual
            })
    
    con.close()
    
    return {
        'laps_duplicates': len(lap_dups),
        'clean_laps_duplicates': len(clean_dups),
        'stints_duplicates': len(stint_dups),
        'stints_with_missing_laps': len(missing_laps),
        'missing_laps_samples': missing_laps[:20]
    }

def main():
    print("=" * 60)
    print("STAGE 1: DATABASE FORENSIC INSPECTION")
    print("=" * 60)
    
    report = {
        'timestamp': datetime.now().isoformat(),
        'database_path': str(DB_PATH),
        'cache_dir': str(CACHE_DIR)
    }
    
    print("\n1. Inspecting database schema...")
    report['schema'] = inspect_database_schema()
    
    print("2. Inspecting stint boundaries...")
    report['stint_boundaries'] = inspect_stint_boundaries()
    
    print("3. Inspecting SC/VSC events...")
    report['sc_vsc_events'] = inspect_sc_vsc_events()
    
    print("4. Inspecting pit stops...")
    report['pit_stops'] = inspect_pit_stops()
    
    print("5. Inspecting fuel/track correction...")
    report['fuel_track_correction'] = inspect_fuel_track_correction()
    
    print("6. Inspecting raw cache...")
    report['raw_cache'] = inspect_raw_cache()
    
    print("7. Inspecting tyre age calculation...")
    report['tyre_age_calculation'] = inspect_tyre_age_calculation()
    
    print("8. Inspecting duplicates and missing records...")
    report['duplicates_missing'] = inspect_duplicate_and_missing_records()
    
    # Save report
    output_path = PROJECT_ROOT / "docs" / "DATA_QUALITY_REPORT_V2.md"
    with open(output_path, 'w') as f:
        f.write("# DATA QUALITY REPORT V2 - Stage 1 Inspection\n\n")
        f.write(f"**Generated:** {report['timestamp']}\n")
        f.write(f"**Database:** {report['database_path']}\n")
        f.write(f"**Cache Dir:** {report['cache_dir']}\n\n")
        
        # Schema summary
        f.write("## 1. Database Schema & Row Counts\n\n")
        for table, info in report['schema'].items():
            f.write(f"### {table} ({info['row_count']:,} rows)\n")
            f.write("| Column | Type | NotNull | PK |\n|--------|------|---------|----|\n")
            for col in info['columns']:
                f.write(f"| {col['name']} | {col['type']} | {col['notnull']} | {col['pk']} |\n")
            f.write("\n")
        
        # Stint boundaries
        f.write("## 2. Stint Boundary Analysis\n\n")
        sb = report['stint_boundaries']
        f.write(f"- Total stints: {sb['total_stints']}\n")
        f.write(f"- Stints with tyre_age_at_start > 0: {sb['stints_with_age_at_start_gt_0']}\n")
        f.write(f"- Laps without stint assignment: {sb['laps_without_stint']}\n")
        f.write(f"- Gaps between stints: {len([g for g in sb['gaps'] if g.get('gap_size', 0) > 0])}\n")
        f.write(f"- Overlaps between stints: {len([g for g in sb['gaps'] if g.get('type') == 'OVERLAP'])}\n")
        if sb['gaps']:
            f.write("\n### Gap/Overlap Details (first 20)\n")
            for g in sb['gaps'][:20]:
                f.write(f"- Session {g['session_key']}, Driver {g['driver_number']}, Stint {g['stint_n']}: ")
                if 'gap_size' in g:
                    f.write(f"Gap of {g['gap_size']} laps (missing {g['missing_laps']})\n")
                elif g.get('type') == 'OVERLAP':
                    f.write(f"Overlap of {g['overlap_size']} laps\n")
        
        # SC/VSC events
        f.write("\n## 3. Safety Car / VSC Event Extraction\n\n")
        sc = report['sc_vsc_events']
        f.write("### Race Event Categories\n")
        for c in sc['categories']:
            f.write(f"- {c['category']} / {c['flag']}: {c['cnt']}\n")
        
        f.write("\n### SafetyCar Category Messages\n")
        for m in sc['sc_messages']:
            f.write(f"- {m['message']}: {m['cnt']}\n")
        
        f.write("\n### Flag Category (what Phase 2 currently checks)\n")
        for fe in sc['flag_events']:
            f.write(f"- {fe['flag']}: {fe['cnt']}\n")
        
        f.write(f"\n### sc_periods table: {sc['sc_periods_count']} periods\n")
        f.write(f"- Unclosed periods (date_end NULL): {sc['sc_periods_unclosed']}\n")
        
        # Pit stops
        f.write("\n## 4. Pit Stop Data Quality\n\n")
        ps = report['pit_stops']
        f.write(f"- Total pit stops: {ps['total_pit_stops']}\n")
        f.write(f"- With pit_duration: {ps['with_pit_duration']}\n")
        f.write(f"- With lane_duration: {ps['with_lane_duration']}\n")
        f.write(f"- With stop_duration: {ps['with_stop_duration']}\n")
        f.write(f"- Duplicate pit stops: {ps['duplicates']}\n")
        f.write(f"- Pits misaligned with stints: {ps['misaligned_pits']}\n")
        f.write(f"- Pit duration stats: mean={ps['pit_duration_stats'].get('mean', 0):.1f}s, median={ps['pit_duration_stats'].get('50%', 0):.1f}s\n")
        
        # Fuel/track correction
        f.write("\n## 5. Fuel/Track Correction Analysis\n\n")
        ft = report['fuel_track_correction']
        f.write(f"- Sample size: {ft['sample_size']}\n")
        f.write(f"- Corrected lap time range: {ft['corrected_range'][0]:.3f} - {ft['corrected_range'][1]:.3f}\n")
        f.write(f"- Raw lap time range: {ft['raw_range'][0]:.3f} - {ft['raw_range'][1]:.3f}\n")
        f.write("\n### Trend Analysis (per stint)\n")
        for t in ft['trends'][:30]:
            f.write(f"- Session {t['session_key']}, Driver {t['driver_number']}, Stint {t['stint_number']} ({t['compound']}): ")
            f.write(f"raw_trend={t['raw_trend']:.4f}, corrected_trend={t['corrected_trend']:.4f}\n")
        
        # Raw cache
        f.write("\n## 6. Raw API Cache\n\n")
        rc = report['raw_cache']
        f.write(f"- Total cache files: {rc['total_cache_files']}\n")
        for name, info in rc['sample'].items():
            f.write(f"- {name}: {info.get('rows', 'N/A')} rows, keys: {info.get('keys', [])}\n")
        
        # Tyre age calculation
        f.write("\n## 7. Tyre Age Calculation Verification\n\n")
        ta = report['tyre_age_calculation']
        f.write(f"- Total laps checked: {ta['total_laps_checked']}\n")
        f.write(f"- Tyre age calculation errors: {ta['tyre_age_calculation_errors']}\n")
        f.write(f"- Invalid tyre age count: {ta['invalid_tyre_age_count']}\n")
        f.write("- Tyre age at start distribution:\n")
        for age, cnt in sorted(ta['tyre_age_at_start_distribution'].items()):
            f.write(f"  - Age {age}: {cnt}\n")
        if ta['error_samples']:
            f.write("\n### Error samples:\n")
            for e in ta['error_samples']:
                f.write(f"- Session {e['session_key']}, Driver {e['driver_number']}, Stint {e['stint_number']}\n")
                f.write(f"  Expected: {e['expected']}, Actual: {e['actual']}\n")
        
        # Duplicates and missing
        f.write("\n## 8. Duplicate and Missing Records\n\n")
        dm = report['duplicates_missing']
        f.write(f"- Laps duplicates: {dm['laps_duplicates']}\n")
        f.write(f"- Clean laps duplicates: {dm['clean_laps_duplicates']}\n")
        f.write(f"- Stints duplicates: {dm['stints_duplicates']}\n")
        f.write(f"- Stints with missing laps: {dm['stints_with_missing_laps']}\n")
        if dm['missing_laps_samples']:
            f.write("\n### Missing laps samples:\n")
            for m in dm['missing_laps_samples']:
                f.write(f"- Session {m['session_key']}, Driver {m['driver_number']}, Stint {m['stint_number']}: Expected {m['expected']}, Got {m['actual']}, Missing {m['missing']}\n")
        
        f.write("\n---\n*End of Stage 1 Inspection Report*\n")
    
    print(f"\nReport saved to {output_path}")
    print("Stage 1 inspection complete. Review DATA_QUALITY_REPORT_V2.md before proceeding.")

if __name__ == "__main__":
    main()