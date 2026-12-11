#!/usr/bin/env python
"""FastF1 access probe using only this project's credentials.env or .env."""
from __future__ import annotations

import argparse
import os
import sys
from typing import Optional

from f1_strategy.paths import CACHE_DIR, ENV_FILES


def load_credentials() -> bool:
    try:
        from dotenv import load_dotenv
    except ImportError:
        print("python-dotenv is not installed")
        return False
    for path in ENV_FILES:
        if not path.is_file():
            continue
        load_dotenv(path, override=False)
        for key in ("F1_USERNAME", "F1_PASSWORD"):
            if os.getenv(key):
                os.environ[key] = os.environ[key].strip()
        if os.getenv("F1_USERNAME") and os.getenv("F1_PASSWORD"):
            return True
    return False


def probe(year: int, round_number: int, anonymous: bool) -> bool:
    if anonymous:
        os.environ.pop("F1_USERNAME", None)
        os.environ.pop("F1_PASSWORD", None)
        print("Mode: anonymous")
    elif not load_credentials():
        print("No project credentials found in credentials.env or .env")
        return False
    else:
        print("Mode: authenticated")

    try:
        import fastf1
    except ImportError as exc:
        print(f"FastF1 is not installed: {exc}")
        return False
    print(f"FastF1 version: {fastf1.__version__}")
    try:
        fastf1.set_auth_method("password")
    except (AttributeError, TypeError, ValueError):
        pass

    cache_dir = CACHE_DIR / "fastf1_probe"
    cache_dir.mkdir(parents=True, exist_ok=True)
    try:
        fastf1.Cache.configure(cache_dir=str(cache_dir))
    except AttributeError:
        fastf1.Cache.enable_cache(str(cache_dir))

    try:
        print(f"Loading {year} round {round_number} race...")
        session = fastf1.get_session(year, round_number, "R")
        session.load(laps=True, telemetry=False, weather=True, messages=False)
        laps = session.laps
        if laps is None or laps.empty:
            print("FAILED: no laps returned")
            return False
        print(f"SUCCESS: {len(laps)} laps")
        columns = ["Driver", "LapNumber", "LapTime", "Compound", "TyreLife",
                   "PitOutTime", "PitInTime", "Stint"]
        print(laps[[c for c in columns if c in laps.columns]].head(3).to_string(index=False))
        if session.weather_data is not None:
            print(f"Weather rows: {len(session.weather_data)}")
        return True
    except Exception as exc:
        print(f"FAILED: {type(exc).__name__}: {exc}")
        return False


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Probe FastF1 access")
    parser.add_argument("--year", type=int, default=2024)
    parser.add_argument("--round", type=int, default=1)
    parser.add_argument("--anonymous", action="store_true")
    args = parser.parse_args(argv)
    ok = probe(args.year, args.round, args.anonymous)
    print("RESULT:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
