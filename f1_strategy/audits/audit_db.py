import sqlite3

from f1_strategy.paths import DB_PATH


def main() -> None:
    con = sqlite3.connect(DB_PATH)
    cur = con.cursor()

    print("=== TABLES ===")
    tables = cur.execute(
        "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name"
    ).fetchall()
    for table in tables:
        print(f"  {table[0]}")

    print("\n=== ROW COUNTS ===")
    tables = [
        "meetings", "sessions", "drivers", "laps", "stints", "pit_stops",
        "race_events", "weather", "intervals", "positions", "clean_laps",
        "lap_exclusions", "sc_periods", "tyre_model_fits", "baseline_models",
        "survival_results", "pit_loss_model", "sc_vsc_model",
    ]
    for table in tables:
        try:
            count = cur.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
            print(f"  {table}: {count:,}")
        except Exception as exc:
            print(f"  {table}: ERROR - {exc}")

    con.close()


if __name__ == "__main__":
    main()
