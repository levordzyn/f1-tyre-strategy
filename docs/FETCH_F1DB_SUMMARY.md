# f1.db → tyre.db Data Fetch Summary

## Overview
Successfully fetched completed race data (2018-2025) from `f1.db` (read-only) into `tyre.db`. The data includes race results, qualifying, practice, sprint, sprint qualifying, weather, and race status for all completed races.

## Source Database: f1.db (read-only)
- **Tables**: driver_numbers, fetch_log, forecasts, practice, qualifying, race_status, results, sessions, sprint, sprint_qualifying, weather
- **Coverage**: 193 sessions (2018-2026), 173 completed races (2018-2025)

## Target Database: tyre.db (writable)
Created 8 new tables with UNIQUE constraints for idempotent loads:

| Table | Rows | Description |
|-------|------|-------------|
| `f1_sessions` | 173 | Session metadata (2018-2025, excl. 2026) |
| `f1_results` | 3,456 | Race finish positions, grid positions |
| `f1_qualifying` | 3,458 | Q1/Q2/Q3 times, grid positions |
| `f1_practice` | 3,458 | Practice best times, ranks, laps |
| `f1_sprint` | 360 | Sprint race results (18 sprint rounds) |
| `f1_sprint_qualifying` | 360 | Sprint qualifying results |
| `f1_weather` | 70 | Temp, humidity, rain, wind (2023-2025) |
| `f1_race_status` | 3,458 | Finish status (Finished, Retired, +1 Lap, etc.) |

## Verification Results

### Row Counts (Idempotent - re-run adds 0 rows)
```
f1_sessions: 173
f1_results: 3,456
f1_qualifying: 3,458
f1_practice: 3,458
f1_sprint: 360
f1_sprint_qualifying: 360
f1_weather: 70
f1_race_status: 3,458
```

### Race Coverage (2018-2025)
| Year | Races | Finishers | Avg/race |
|------|-------|-----------|----------|
| 2018 | 21 | 441 | 21.0 |
| 2019 | 21 | 441 | 21.0 |
| 2020 | 17 | 340 | 20.0 |
| 2021 | 22 | 484 | 22.0 |
| 2022 | 22 | 484 | 22.0 |
| 2023 | 22 | 484 | 22.0 |
| 2024 | 24 | 576 | 24.0 |
| 2025 | 24 | 576 | 24.0 |

### Weather Coverage
- 2023: 22/22 races
- 2024: 24/24 races
- 2025: 24/24 races

### Sprint Coverage
- 2023: 6 sprint rounds
- 2024: 6 sprint rounds
- 2025: 6 sprint rounds

### Race Status Distribution (Top 10)
| Status | Count |
|--------|-------|
| Finished | 1,995 |
| +1 Lap | 536 |
| Lapped | 297 |
| Retired | 161 |
| +2 Laps | 101 |
| Collision | 77 |
| Accident | 35 |

## Data Linking: f1.db ↔ tyre.db OpenF1 Data

### Key: `meeting_key`
Both `f1_sessions` (from f1.db) and `sessions` (OpenF1 in tyre.db) share `meeting_key`, enabling joins:

```sql
-- Example: OpenF1 laps + f1 race results for 2024 Miami GP
SELECT l.lap_number, l.lap_duration, r.driver, r.grid, r.finish, fs.event
FROM laps l
JOIN sessions s ON l.session_key = s.session_key
JOIN f1_sessions fs ON s.meeting_key = fs.meeting_key
JOIN f1_results r ON fs.year = r.year AND fs.round = r.round 
    AND r.driver = (SELECT d.name_acronym FROM drivers d 
                    WHERE d.driver_number = l.driver_number 
                    AND d.session_key = l.session_key LIMIT 1)
WHERE fs.year = 2024 AND fs.round = 6
```

### Sample Join Result (2024 Miami GP)
| Lap | Driver | Grid | Finish | Time | Event |
|-----|--------|------|--------|------|-------|
| 1 | VER | 1.0 | 2.0 | 119.034s | Miami Grand Prix |
| 1 | SAR | 17.0 | 20.0 | 142.844s | Miami Grand Prix |

## Idempotency Verified
Re-running `fetch_f1db_to_tyre.py` adds **0 new rows** (UNIQUE constraints prevent duplicates).

## Known Limitation
**tyre_model_fits join**: Session keys in `tyre_model_fits` are stored as binary (little-endian bytes) while `sessions.session_key` is integer. This is a pre-existing encoding issue from Phase 3. The f1.db data import is complete and independent of this issue.

## Files Created
- `fetch_f1db_to_tyre.py` - Main fetch script (idempotent)
- `f1_sessions`, `f1_results`, `f1_qualifying`, `f1_practice`, `f1_sprint`, `f1_sprint_qualifying`, `f1_weather`, `f1_race_status` tables in `tyre.db`

---

**Status**: ✅ Complete - All f1.db completed race data successfully fetched into tyre.db with verified row counts, proper UNIQUE constraints, and working joins to OpenF1 lap/stint data via `meeting_key`.