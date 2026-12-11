import sqlite3
import pandas as pd
import numpy as np

from f1_strategy.paths import DB_PATH


def main() -> None:
    con = sqlite3.connect(DB_PATH)

    # 1. Check why tyre_model_fits has wrong session_keys
    print("=== DEBUG: tyre_model_fits session_key issue ===")
    df = pd.read_sql("""
        SELECT session_key, driver_number, stint_number, compound, COUNT(*) as cnt
        FROM tyre_model_fits
        GROUP BY session_key, driver_number, stint_number, compound
    """, con)
    print(df.to_string())

    # 2. Check clean_laps session_keys and stint_numbers
    print("\n=== clean_laps session_key distribution ===")
    df = pd.read_sql("""
        SELECT session_key, COUNT(*) as cnt
        FROM clean_laps
        GROUP BY session_key
        ORDER BY cnt DESC
    """, con)
    print(df.to_string())

    # 3. Check clean_laps stint_number distribution
    print("\n=== clean_laps stint_number distribution ===")
    df = pd.read_sql("""
        SELECT stint_number, COUNT(*) as cnt
        FROM clean_laps
        GROUP BY stint_number
        ORDER BY stint_number
    """, con)
    print(df.to_string())

    # 4. Check clean_laps driver_number distribution
    print("\n=== clean_laps driver_number distribution ===")
    df = pd.read_sql("""
        SELECT driver_number, COUNT(*) as cnt
        FROM clean_laps
        GROUP BY driver_number
        ORDER BY driver_number
    """, con)
    print(df.to_string())

    # 5. Check stints table for session 7779
    print("\n=== stints for session 7779 ===")
    df = pd.read_sql("""
        SELECT driver_number, stint_number, compound, lap_start, lap_end, tyre_age_at_start
        FROM stints
        WHERE session_key = 7779
        ORDER BY driver_number, stint_number
    """, con)
    print(df.to_string())

    # 6. Check clean_laps for session 7779, driver 18
    print("\n=== clean_laps for session 7779, driver 18 ===")
    df = pd.read_sql("""
        SELECT lap_number, stint_number, compound, tyre_age, tyre_age_at_start, lap_duration, corrected_lap_time
        FROM clean_laps
        WHERE session_key = 7779 AND driver_number = 18
        ORDER BY lap_number
    """, con)
    print(df.to_string())

    # 7. Check stints for session 7779, driver 18
    print("\n=== stints for session 7779, driver 18 ===")
    df = pd.read_sql("""
        SELECT stint_number, compound, lap_start, lap_end, tyre_age_at_start
        FROM stints
        WHERE session_key = 7779 AND driver_number = 18
        ORDER BY stint_number
    """, con)
    print(df.to_string())

    # 8. Check if stint assignment in clean_laps matches stints table
    print("\n=== Stint assignment verification for session 7779 ===")
    df = pd.read_sql("""
        SELECT 
            cl.lap_number,
            cl.stint_number as cl_stint,
            cl.compound as cl_compound,
            cl.tyre_age_at_start as cl_tas,
            st.stint_number as st_stint,
            st.compound as st_compound,
            st.lap_start,
            st.lap_end,
            st.tyre_age_at_start as st_tas
        FROM clean_laps cl
        LEFT JOIN stints st 
            ON cl.session_key = st.session_key 
            AND cl.driver_number = st.driver_number
            AND cl.lap_number BETWEEN st.lap_start AND st.lap_end
        WHERE cl.session_key = 7779 AND cl.driver_number = 18
        ORDER BY cl.lap_number
    """, con)
    print(df.to_string())

    # 9. Check tyre_model_baseline.py fit_stint_models logic
    print("\n=== Simulating fit_stint_models grouping ===")
    df = pd.read_sql("""
        SELECT session_key, driver_number, stint_number, COUNT(*) as laps
        FROM clean_laps
        WHERE corrected_lap_time IS NOT NULL
        GROUP BY session_key, driver_number, stint_number
        HAVING COUNT(*) >= 5
        ORDER BY session_key, driver_number, stint_number
        LIMIT 20
    """, con)
    print(df.to_string())

    # 10. Check how many valid groups per fuel/track combo
    print("\n=== Valid stint groups per session ===")
    df = pd.read_sql("""
        SELECT session_key, COUNT(DISTINCT driver_number || '_' || stint_number) as stint_groups
        FROM clean_laps
        WHERE corrected_lap_time IS NOT NULL AND stint_number IS NOT NULL
        GROUP BY session_key
        ORDER BY session_key
    """, con)
    print(df.to_string())

    # 11. Check sc_periods issues
    print("\n=== sc_periods validation ===")
    df = pd.read_sql("""
        SELECT 
            session_key, type, lap_start, lap_end,
            CASE WHEN lap_end < lap_start THEN 'INVALID: end < start' ELSE 'OK' END as validation,
            date_end
        FROM sc_periods
        ORDER BY session_key, lap_start
    """, con)
    print(df.to_string())

    # 12. Check race_events for SafetyCar category
    print("\n=== race_events SafetyCar category ===")
    df = pd.read_sql("""
        SELECT category, flag, message, COUNT(*) as cnt
        FROM race_events
        WHERE category = 'SafetyCar'
        GROUP BY category, flag, message
        ORDER BY cnt DESC
    """, con)
    print(df.to_string())

    # 13. Check if clean_laps stint_number is integer or float
    print("\n=== clean_laps stint_number dtype ===")
    df = pd.read_sql("SELECT stint_number FROM clean_laps LIMIT 10", con)
    print(df['stint_number'].apply(type).value_counts())

    # 14. Check tyre_model_fits UNIQUE constraint issue
    print("\n=== tyre_model_fits UNIQUE constraint check ===")
    df = pd.read_sql("""
        SELECT session_key, driver_number, stint_number, fuel_effect, track_evo_effect, model_type, COUNT(*) as cnt
        FROM tyre_model_fits
        GROUP BY session_key, driver_number, stint_number, fuel_effect, track_evo_effect, model_type
        HAVING COUNT(*) > 1
    """, con)
    print(df.to_string())

    con.close()


if __name__ == "__main__":
    main()
