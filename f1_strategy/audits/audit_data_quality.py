import sqlite3
import pandas as pd
import numpy as np

from f1_strategy.paths import DB_PATH


def main() -> None:
    con = sqlite3.connect(DB_PATH)

    # 1. Check tyre_model_fits - only 12 rows?
    print("=== tyre_model_fits ===")
    df = pd.read_sql("SELECT * FROM tyre_model_fits", con)
    print(f"Rows: {len(df)}")
    print(df[['session_key', 'driver_number', 'stint_number', 'compound', 'fuel_effect', 'track_evo_effect', 'n_laps', 'slope', 'intercept', 'r2']].to_string())

    # 2. Check clean_laps tyre_age distribution
    print("\n=== clean_laps tyre_age stats ===")
    df = pd.read_sql("SELECT tyre_age, compound, corrected_lap_time, stint_number FROM clean_laps", con)
    print(df.groupby('compound')['tyre_age'].describe())
    print(f"\nTotal clean laps: {len(df)}")
    print(f"Unique sessions: {pd.read_sql('SELECT DISTINCT session_key FROM clean_laps', con)['session_key'].nunique()}")

    # 3. Check stints - tyre_age_at_start and compound
    print("\n=== stints ===")
    df = pd.read_sql("SELECT stint_number, compound, tyre_age_at_start, lap_start, lap_end, driver_number, session_key FROM stints", con)
    print(f"Total stints: {len(df)}")
    print(df['compound'].value_counts())
    print(f"\n tyre_age_at_start distribution:")
    print(df['tyre_age_at_start'].value_counts().sort_index())

    # 4. Check pit_stops
    print("\n=== pit_stops ===")
    df = pd.read_sql("SELECT * FROM pit_stops", con)
    print(f"Total pit stops: {len(df)}")
    print(df[['pit_duration', 'lane_duration', 'stop_duration']].describe())
    print(f"\nNull pit_duration: {df['pit_duration'].isna().sum()}")
    print(f"Null lane_duration: {df['lane_duration'].isna().sum()}")
    print(f"Null stop_duration: {df['stop_duration'].isna().sum()}")

    # 5. Check lap_exclusions
    print("\n=== lap_exclusions ===")
    df = pd.read_sql("SELECT reason_code, COUNT(*) as cnt FROM lap_exclusions GROUP BY reason_code ORDER BY cnt DESC", con)
    print(df.to_string())

    # 6. Check sc_periods
    print("\n=== sc_periods ===")
    df = pd.read_sql("SELECT * FROM sc_periods", con)
    print(df.to_string())

    # 7. Check sessions for total_laps
    print("\n=== sessions (checking total_laps) ===")
    df = pd.read_sql("SELECT session_key, session_name, circuit_short_name, year, date_start FROM sessions WHERE session_name IN ('Race', 'Sprint') ORDER BY date_start", con)
    print(f"Total race/sprint sessions: {len(df)}")

    # 8. Check clean_laps stint_number mapping
    print("\n=== clean_laps stint mapping ===")
    df = pd.read_sql("SELECT session_key, driver_number, stint_number, COUNT(*) as laps FROM clean_laps GROUP BY session_key, driver_number, stint_number ORDER BY session_key, driver_number, stint_number LIMIT 20", con)
    print(df.to_string())

    # 9. Check corrected_lap_time values
    print("\n=== corrected_lap_time stats ===")
    df = pd.read_sql("SELECT corrected_lap_time, compound, tyre_age FROM clean_laps WHERE corrected_lap_time IS NOT NULL", con)
    print(df.groupby('compound')['corrected_lap_time'].describe())
    print(f"\nOverall: mean={df['corrected_lap_time'].mean():.3f}, std={df['corrected_lap_time'].std():.3f}")
    print(f"Min: {df['corrected_lap_time'].min():.3f}, Max: {df['corrected_lap_time'].max():.3f}")

    # 10. Check tyre_model_fits in detail
    print("\n=== tyre_model_fits detail ===")
    df = pd.read_sql("SELECT * FROM tyre_model_fits", con)
    print(df.to_string())

    # 11. Check baseline_models
    print("\n=== baseline_models ===")
    df = pd.read_sql("SELECT baseline_type, COUNT(*) as cnt FROM baseline_models GROUP BY baseline_type", con)
    print(df.to_string())

    # 12. Check race_events for SC/VSC
    print("\n=== race_events (Flag category) ===")
    df = pd.read_sql("SELECT flag, category, COUNT(*) as cnt FROM race_events WHERE category='Flag' GROUP BY flag, category ORDER BY cnt DESC", con)
    print(df.to_string())

    # 13. Check intervals for traffic
    print("\n=== intervals sample ===")
    df = pd.read_sql("SELECT * FROM intervals LIMIT 5", con)
    print(df.to_string())

    con.close()


if __name__ == "__main__":
    main()
