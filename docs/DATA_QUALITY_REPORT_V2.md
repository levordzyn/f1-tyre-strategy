# DATA QUALITY REPORT V2 - Stage 1 Inspection

**Generated:** 2026-11-17T07:55:04.875931
**Database:** tyre.db
**Cache Dir:** cache\openf1

## 1. Database Schema & Row Counts

### baseline_models (8,457 rows)
| Column | Type | NotNull | PK |
|--------|------|---------|----|
| id | INTEGER | 0 | 1 |
| session_key | INTEGER | 0 | 0 |
| driver_number | INTEGER | 0 | 0 |
| stint_number | INTEGER | 0 | 0 |
| compound | TEXT | 0 | 0 |
| baseline_type | TEXT | 0 | 0 |
| fuel_effect | REAL | 0 | 0 |
| track_evo_effect | REAL | 0 | 0 |
| slope | REAL | 0 | 0 |
| intercept | REAL | 0 | 0 |
| n_laps | INTEGER | 0 | 0 |
| created_at | TEXT | 0 | 0 |

### clean_laps (16,971 rows)
| Column | Type | NotNull | PK |
|--------|------|---------|----|
| id | INTEGER | 0 | 1 |
| session_key | INTEGER | 0 | 0 |
| driver_number | INTEGER | 0 | 0 |
| lap_number | INTEGER | 0 | 0 |
| date_start | TEXT | 0 | 0 |
| lap_duration | REAL | 0 | 0 |
| duration_sector_1 | REAL | 0 | 0 |
| duration_sector_2 | REAL | 0 | 0 |
| duration_sector_3 | REAL | 0 | 0 |
| i1_speed | REAL | 0 | 0 |
| i2_speed | REAL | 0 | 0 |
| st_speed | REAL | 0 | 0 |
| is_pit_out_lap | INTEGER | 0 | 0 |
| stint_number | INTEGER | 0 | 0 |
| compound | TEXT | 0 | 0 |
| tyre_age_at_start | INTEGER | 0 | 0 |
| tyre_age | INTEGER | 0 | 0 |
| stint_laps_remaining | INTEGER | 0 | 0 |
| corrected_lap_time | REAL | 0 | 0 |

### drivers (1,436 rows)
| Column | Type | NotNull | PK |
|--------|------|---------|----|
| driver_number | INTEGER | 0 | 1 |
| session_key | INTEGER | 0 | 2 |
| meeting_key | INTEGER | 0 | 0 |
| broadcast_name | TEXT | 0 | 0 |
| full_name | TEXT | 0 | 0 |
| name_acronym | TEXT | 0 | 0 |
| team_name | TEXT | 0 | 0 |
| team_colour | TEXT | 0 | 0 |
| first_name | TEXT | 0 | 0 |
| last_name | TEXT | 0 | 0 |
| country_code | TEXT | 0 | 0 |

### fetch_log (877 rows)
| Column | Type | NotNull | PK |
|--------|------|---------|----|
| id | INTEGER | 0 | 1 |
| endpoint | TEXT | 1 | 0 |
| params | TEXT | 1 | 0 |
| rows_fetched | INTEGER | 1 | 0 |
| fetched_at | TEXT | 1 | 0 |
| status | TEXT | 1 | 0 |
| error_msg | TEXT | 0 | 0 |

### intervals (1,467,500 rows)
| Column | Type | NotNull | PK |
|--------|------|---------|----|
| id | INTEGER | 0 | 1 |
| session_key | INTEGER | 0 | 0 |
| meeting_key | INTEGER | 0 | 0 |
| date | TEXT | 0 | 0 |
| driver_number | INTEGER | 0 | 0 |
| interval | REAL | 0 | 0 |
| gap_to_leader | REAL | 0 | 0 |

### lap_exclusions (27,069 rows)
| Column | Type | NotNull | PK |
|--------|------|---------|----|
| id | INTEGER | 0 | 1 |
| session_key | INTEGER | 0 | 0 |
| driver_number | INTEGER | 0 | 0 |
| lap_number | INTEGER | 0 | 0 |
| reason_code | TEXT | 0 | 0 |
| reason | TEXT | 0 | 0 |

### laps (69,213 rows)
| Column | Type | NotNull | PK |
|--------|------|---------|----|
| id | INTEGER | 0 | 1 |
| session_key | INTEGER | 0 | 0 |
| meeting_key | INTEGER | 0 | 0 |
| driver_number | INTEGER | 0 | 0 |
| lap_number | INTEGER | 0 | 0 |
| date_start | TEXT | 0 | 0 |
| lap_duration | REAL | 0 | 0 |
| duration_sector_1 | REAL | 0 | 0 |
| duration_sector_2 | REAL | 0 | 0 |
| duration_sector_3 | REAL | 0 | 0 |
| i1_speed | REAL | 0 | 0 |
| i2_speed | REAL | 0 | 0 |
| st_speed | REAL | 0 | 0 |
| is_pit_out_lap | INTEGER | 0 | 0 |
| segments_sector_1 | TEXT | 0 | 0 |
| segments_sector_2 | TEXT | 0 | 0 |
| segments_sector_3 | TEXT | 0 | 0 |

### meetings (74 rows)
| Column | Type | NotNull | PK |
|--------|------|---------|----|
| meeting_key | INTEGER | 0 | 1 |
| meeting_name | TEXT | 0 | 0 |
| meeting_official_name | TEXT | 0 | 0 |
| location | TEXT | 0 | 0 |
| country_code | TEXT | 0 | 0 |
| circuit_key | INTEGER | 0 | 0 |
| circuit_short_name | TEXT | 0 | 0 |
| date_start | TEXT | 0 | 0 |
| date_end | TEXT | 0 | 0 |
| year | INTEGER | 0 | 0 |
| is_cancelled | INTEGER | 0 | 0 |

### mixed_effects_final (6 rows)
| Column | Type | NotNull | PK |
|--------|------|---------|----|
| id | INTEGER | 0 | 1 |
| param_name | TEXT | 0 | 0 |
| param_value | REAL | 0 | 0 |
| param_se | REAL | 0 | 0 |
| model_type | TEXT | 0 | 0 |
| fuel_effect | REAL | 0 | 0 |
| track_evo_effect | REAL | 0 | 0 |
| n_obs | INTEGER | 0 | 0 |
| aic | REAL | 0 | 0 |
| bic | REAL | 0 | 0 |
| created_at | TEXT | 0 | 0 |

### pit_loss_model (24 rows)
| Column | Type | NotNull | PK |
|--------|------|---------|----|
| id | INTEGER | 0 | 1 |
| circuit | TEXT | 0 | 0 |
| pit_median | REAL | 0 | 0 |
| pit_mean | REAL | 0 | 0 |
| pit_std | REAL | 0 | 0 |
| pit_count | INTEGER | 0 | 0 |
| pit_q25 | REAL | 0 | 0 |
| pit_q75 | REAL | 0 | 0 |
| pit_se | REAL | 0 | 0 |
| delta_median | REAL | 0 | 0 |
| delta_mean | REAL | 0 | 0 |
| delta_std | REAL | 0 | 0 |
| delta_count | INTEGER | 0 | 0 |
| delta_se | REAL | 0 | 0 |
| pit_loss_best | REAL | 0 | 0 |
| pit_loss_se_best | REAL | 0 | 0 |
| created_at | TEXT | 0 | 0 |

### pit_stops (2,090 rows)
| Column | Type | NotNull | PK |
|--------|------|---------|----|
| id | INTEGER | 0 | 1 |
| session_key | INTEGER | 0 | 0 |
| meeting_key | INTEGER | 0 | 0 |
| driver_number | INTEGER | 0 | 0 |
| lap_number | INTEGER | 0 | 0 |
| date | TEXT | 0 | 0 |
| stop_duration | REAL | 0 | 0 |
| lane_duration | REAL | 0 | 0 |
| pit_duration | REAL | 0 | 0 |

### positions (30,960 rows)
| Column | Type | NotNull | PK |
|--------|------|---------|----|
| id | INTEGER | 0 | 1 |
| session_key | INTEGER | 0 | 0 |
| meeting_key | INTEGER | 0 | 0 |
| date | TEXT | 0 | 0 |
| driver_number | INTEGER | 0 | 0 |
| position | INTEGER | 0 | 0 |

### race_events (7,849 rows)
| Column | Type | NotNull | PK |
|--------|------|---------|----|
| id | INTEGER | 0 | 1 |
| session_key | INTEGER | 0 | 0 |
| meeting_key | INTEGER | 0 | 0 |
| date | TEXT | 0 | 0 |
| driver_number | INTEGER | 0 | 0 |
| lap_number | INTEGER | 0 | 0 |
| category | TEXT | 0 | 0 |
| flag | TEXT | 0 | 0 |
| scope | TEXT | 0 | 0 |
| sector | INTEGER | 0 | 0 |
| qualifying_phase | INTEGER | 0 | 0 |
| message | TEXT | 0 | 0 |

### sc_periods (79 rows)
| Column | Type | NotNull | PK |
|--------|------|---------|----|
| session_key | INTEGER | 0 | 0 |
| circuit | TEXT | 0 | 0 |
| year | INTEGER | 0 | 0 |
| type | TEXT | 0 | 0 |
| lap_start | INTEGER | 0 | 0 |
| lap_end | INTEGER | 0 | 0 |
| date_start | TEXT | 0 | 0 |
| date_end | TEXT | 0 | 0 |

### sc_vsc_model (21 rows)
| Column | Type | NotNull | PK |
|--------|------|---------|----|
| id | INTEGER | 0 | 1 |
| param_name | TEXT | 0 | 0 |
| param_value | REAL | 0 | 0 |
| created_at | TEXT | 0 | 0 |

### sessions (304 rows)
| Column | Type | NotNull | PK |
|--------|------|---------|----|
| session_key | INTEGER | 0 | 1 |
| meeting_key | INTEGER | 0 | 0 |
| session_type | TEXT | 0 | 0 |
| session_name | TEXT | 0 | 0 |
| date_start | TEXT | 0 | 0 |
| date_end | TEXT | 0 | 0 |
| circuit_key | INTEGER | 0 | 0 |
| circuit_short_name | TEXT | 0 | 0 |
| year | INTEGER | 0 | 0 |
| is_cancelled | INTEGER | 0 | 0 |

### sim_results (10,000 rows)
| Column | Type | NotNull | PK |
|--------|------|---------|----|
| id | INTEGER | 0 | 1 |
| simulation | INTEGER | 0 | 0 |
| strategy | TEXT | 0 | 0 |
| total_time | REAL | 0 | 0 |
| created_at | TEXT | 0 | 0 |

### sim_summary (100 rows)
| Column | Type | NotNull | PK |
|--------|------|---------|----|
| id | INTEGER | 0 | 1 |
| strategy | TEXT | 0 | 0 |
| mean_time | REAL | 0 | 0 |
| std_time | REAL | 0 | 0 |
| median_time | REAL | 0 | 0 |
| q25_time | REAL | 0 | 0 |
| q75_time | REAL | 0 | 0 |
| min_time | REAL | 0 | 0 |
| max_time | REAL | 0 | 0 |
| win_prob | REAL | 0 | 0 |
| n_sims | INTEGER | 0 | 0 |
| created_at | TEXT | 0 | 0 |

### sqlite_sequence (19 rows)
| Column | Type | NotNull | PK |
|--------|------|---------|----|
| name |  | 0 | 0 |
| seq |  | 0 | 0 |

### stints (3,767 rows)
| Column | Type | NotNull | PK |
|--------|------|---------|----|
| id | INTEGER | 0 | 1 |
| session_key | INTEGER | 0 | 0 |
| meeting_key | INTEGER | 0 | 0 |
| driver_number | INTEGER | 0 | 0 |
| stint_number | INTEGER | 0 | 0 |
| lap_start | INTEGER | 0 | 0 |
| lap_end | INTEGER | 0 | 0 |
| compound | TEXT | 0 | 0 |
| tyre_age_at_start | INTEGER | 0 | 0 |

### survival_results (3 rows)
| Column | Type | NotNull | PK |
|--------|------|---------|----|
| id | INTEGER | 0 | 1 |
| compound | TEXT | 0 | 0 |
| n_stints | INTEGER | 0 | 0 |
| median_slope | REAL | 0 | 0 |
| obs_median_stint | REAL | 0 | 0 |
| econ_life_pitloss | REAL | 0 | 0 |
| fixed_life_8s | REAL | 0 | 0 |
| fixed_life_10s | REAL | 0 | 0 |
| fixed_life_12s | REAL | 0 | 0 |
| weibull_shape | REAL | 0 | 0 |
| weibull_scale | REAL | 0 | 0 |
| km_median | REAL | 0 | 0 |
| fuel_effect | REAL | 0 | 0 |
| track_evo_effect | REAL | 0 | 0 |
| created_at | TEXT | 0 | 0 |

### tyre_model_fits (12 rows)
| Column | Type | NotNull | PK |
|--------|------|---------|----|
| id | INTEGER | 0 | 1 |
| session_key | INTEGER | 0 | 0 |
| driver_number | INTEGER | 0 | 0 |
| stint_number | INTEGER | 0 | 0 |
| compound | TEXT | 0 | 0 |
| tyre_age_at_start | INTEGER | 0 | 0 |
| fuel_effect | REAL | 0 | 0 |
| track_evo_effect | REAL | 0 | 0 |
| n_laps | INTEGER | 0 | 0 |
| slope | REAL | 0 | 0 |
| intercept | REAL | 0 | 0 |
| slope_se | REAL | 0 | 0 |
| intercept_se | REAL | 0 | 0 |
| r2 | REAL | 0 | 0 |
| model_type | TEXT | 0 | 0 |
| created_at | TEXT | 0 | 0 |

### walkforward_results (111 rows)
| Column | Type | NotNull | PK |
|--------|------|---------|----|
| id | INTEGER | 0 | 1 |
| race | TEXT | 0 | 0 |
| variant | TEXT | 0 | 0 |
| status | TEXT | 0 | 0 |
| mae | REAL | 0 | 0 |
| rmse | REAL | 0 | 0 |
| n_train | INTEGER | 0 | 0 |
| n_test | INTEGER | 0 | 0 |
| created_at | TEXT | 0 | 0 |

### weather (10,434 rows)
| Column | Type | NotNull | PK |
|--------|------|---------|----|
| id | INTEGER | 0 | 1 |
| session_key | INTEGER | 0 | 0 |
| meeting_key | INTEGER | 0 | 0 |
| date | TEXT | 0 | 0 |
| track_temperature | REAL | 0 | 0 |
| air_temperature | REAL | 0 | 0 |
| humidity | REAL | 0 | 0 |
| pressure | REAL | 0 | 0 |
| wind_speed | REAL | 0 | 0 |
| wind_direction | REAL | 0 | 0 |
| rainfall | REAL | 0 | 0 |

## 2. Stint Boundary Analysis

- Total stints: 3767
- Stints with tyre_age_at_start > 0: 1076
- Laps without stint assignment: 0
- Gaps between stints: 0
- Overlaps between stints: 0

## 3. Safety Car / VSC Event Extraction

### Race Event Categories
- Other / None: 3448
- Flag / BLUE: 1669
- Flag / CLEAR: 867
- Flag / YELLOW: 391
- Flag / DOUBLE YELLOW: 356
- Drs / None: 253
- SessionStatus / None: 220
- SafetyCar / None: 193
- Flag / GREEN: 190
- Flag / BLACK AND WHITE: 115
- Flag / CHEQUERED: 94
- CarEvent / None: 36
- Flag / RED: 17

### SafetyCar Category Messages
- SAFETY CAR DEPLOYED: 65
- SAFETY CAR IN THIS LAP: 56
- VIRTUAL SAFETY CAR DEPLOYED: 38
- VIRTUAL SAFETY CAR ENDING: 28
- SAFETY CAR THROUGH THE PIT LANE: 6

### Flag Category (what Phase 2 currently checks)
- BLUE: 1669
- CLEAR: 867
- YELLOW: 391
- DOUBLE YELLOW: 356
- GREEN: 190
- BLACK AND WHITE: 115
- CHEQUERED: 94
- RED: 17

### sc_periods table: 79 periods
- Unclosed periods (date_end NULL): 28

## 4. Pit Stop Data Quality

- Total pit stops: 2090
- With pit_duration: 2090
- With lane_duration: 2090
- With stop_duration: 549
- Duplicate pit stops: 0
- Pits misaligned with stints: 0
- Pit duration stats: mean=109.0s, median=23.4s

## 5. Fuel/Track Correction Analysis

- Sample size: 1000
- Corrected lap time range: 79.370 - 143.550
- Raw lap time range: 80.235 - 144.440

### Trend Analysis (per stint)
- Session 7779, Driver 1, Stint 1 (MEDIUM): raw_trend=-0.3482, corrected_trend=-0.3282
- Session 7779, Driver 1, Stint 2 (HARD): raw_trend=0.0070, corrected_trend=0.0270
- Session 7779, Driver 2, Stint 1 (HARD): raw_trend=-0.0580, corrected_trend=-0.0380
- Session 7779, Driver 2, Stint 2 (MEDIUM): raw_trend=-0.0391, corrected_trend=-0.0191
- Session 7779, Driver 4, Stint 2 (HARD): raw_trend=0.0081, corrected_trend=0.0281
- Session 7779, Driver 4, Stint 3 (MEDIUM): raw_trend=-0.0387, corrected_trend=-0.0187
- Session 7779, Driver 10, Stint 1 (MEDIUM): raw_trend=-0.1053, corrected_trend=-0.0853
- Session 7779, Driver 10, Stint 2 (HARD): raw_trend=-0.0585, corrected_trend=-0.0385
- Session 7779, Driver 14, Stint 1 (MEDIUM): raw_trend=-0.0547, corrected_trend=-0.0347
- Session 7779, Driver 14, Stint 2 (HARD): raw_trend=-0.0537, corrected_trend=-0.0337
- Session 7779, Driver 16, Stint 1 (SOFT): raw_trend=-0.1251, corrected_trend=-0.1051
- Session 7779, Driver 16, Stint 2 (HARD): raw_trend=-0.0372, corrected_trend=-0.0172
- Session 7779, Driver 18, Stint 1 (MEDIUM): raw_trend=nan, corrected_trend=nan
- Session 7779, Driver 18, Stint 2 (HARD): raw_trend=nan, corrected_trend=nan
- Session 7779, Driver 20, Stint 1 (MEDIUM): raw_trend=nan, corrected_trend=nan
- Session 7779, Driver 20, Stint 2 (HARD): raw_trend=-0.0477, corrected_trend=-0.0277
- Session 7779, Driver 21, Stint 1 (MEDIUM): raw_trend=-0.0799, corrected_trend=-0.0599
- Session 7779, Driver 21, Stint 2 (HARD): raw_trend=-0.0918, corrected_trend=-0.0718
- Session 7779, Driver 22, Stint 1 (MEDIUM): raw_trend=-0.1057, corrected_trend=-0.0857
- Session 7779, Driver 22, Stint 2 (HARD): raw_trend=-0.0547, corrected_trend=-0.0347
- Session 7779, Driver 23, Stint 1 (MEDIUM): raw_trend=0.0874, corrected_trend=0.1074
- Session 7779, Driver 24, Stint 1 (MEDIUM): raw_trend=0.0305, corrected_trend=0.0505
- Session 7779, Driver 24, Stint 2 (HARD): raw_trend=nan, corrected_trend=nan
- Session 7779, Driver 24, Stint 3 (MEDIUM): raw_trend=-0.0650, corrected_trend=-0.0450
- Session 7779, Driver 27, Stint 1 (MEDIUM): raw_trend=-0.0365, corrected_trend=-0.0165
- Session 7779, Driver 27, Stint 2 (HARD): raw_trend=-0.0643, corrected_trend=-0.0443
- Session 7779, Driver 31, Stint 1 (MEDIUM): raw_trend=0.0565, corrected_trend=0.0765
- Session 7779, Driver 31, Stint 2 (HARD): raw_trend=-0.0537, corrected_trend=-0.0337
- Session 7779, Driver 44, Stint 1 (HARD): raw_trend=-0.0526, corrected_trend=-0.0326
- Session 7779, Driver 44, Stint 2 (MEDIUM): raw_trend=-0.0465, corrected_trend=-0.0265

## 6. Raw API Cache

- Total cache files: 647
- drivers_session_key__10006.json: 20 rows, keys: ['meeting_key', 'session_key', 'driver_number', 'broadcast_name', 'full_name', 'name_acronym', 'team_name', 'team_colour', 'first_name', 'last_name', 'headshot_url', 'country_code']
- drivers_session_key__10014.json: 20 rows, keys: ['meeting_key', 'session_key', 'driver_number', 'broadcast_name', 'full_name', 'name_acronym', 'team_name', 'team_colour', 'first_name', 'last_name', 'headshot_url', 'country_code']
- drivers_session_key__10022.json: 20 rows, keys: ['meeting_key', 'session_key', 'driver_number', 'broadcast_name', 'full_name', 'name_acronym', 'team_name', 'team_colour', 'first_name', 'last_name', 'headshot_url', 'country_code']
- drivers_session_key__10028.json: 20 rows, keys: ['meeting_key', 'session_key', 'driver_number', 'broadcast_name', 'full_name', 'name_acronym', 'team_name', 'team_colour', 'first_name', 'last_name', 'headshot_url', 'country_code']
- drivers_session_key__10033.json: 20 rows, keys: ['meeting_key', 'session_key', 'driver_number', 'broadcast_name', 'full_name', 'name_acronym', 'team_name', 'team_colour', 'first_name', 'last_name', 'headshot_url', 'country_code']
- drivers_session_key__7779.json: 20 rows, keys: ['meeting_key', 'session_key', 'driver_number', 'broadcast_name', 'full_name', 'name_acronym', 'team_name', 'team_colour', 'first_name', 'last_name', 'headshot_url', 'country_code']
- drivers_session_key__7787.json: 20 rows, keys: ['meeting_key', 'session_key', 'driver_number', 'broadcast_name', 'full_name', 'name_acronym', 'team_name', 'team_colour', 'first_name', 'last_name', 'headshot_url', 'country_code']
- drivers_session_key__7953.json: 20 rows, keys: ['meeting_key', 'session_key', 'driver_number', 'broadcast_name', 'full_name', 'name_acronym', 'team_name', 'team_colour', 'first_name', 'last_name', 'headshot_url', 'country_code']
- drivers_session_key__9069.json: 19 rows, keys: ['meeting_key', 'session_key', 'driver_number', 'broadcast_name', 'full_name', 'name_acronym', 'team_name', 'team_colour', 'first_name', 'last_name', 'headshot_url', 'country_code']
- drivers_session_key__9070.json: 20 rows, keys: ['meeting_key', 'session_key', 'driver_number', 'broadcast_name', 'full_name', 'name_acronym', 'team_name', 'team_colour', 'first_name', 'last_name', 'headshot_url', 'country_code']

## 7. Tyre Age Calculation Verification

- Total laps checked: 5000
- Tyre age calculation errors: 384
- Invalid tyre age count: 0
- Tyre age at start distribution:
  - Age 0: 4304
  - Age 1: 248
  - Age 2: 60
  - Age 3: 248
  - Age 4: 7
  - Age 5: 6
  - Age 6: 30
  - Age 7: 82
  - Age 25: 15

### Error samples:
- Session 7779, Driver 1, Stint 1
  Expected: [1, 2, 3], Actual: [13, 15, 17]
- Session 7779, Driver 1, Stint 2
  Expected: [1, 2, 3, 4, 5], Actual: [8, 9, 10, 11, 12]
- Session 7779, Driver 2, Stint 1
  Expected: [1, 2, 3], Actual: [3, 4, 5]
- Session 7779, Driver 2, Stint 2
  Expected: [1, 2, 3, 4, 5], Actual: [9, 20, 22, 23, 26]
- Session 7779, Driver 4, Stint 2
  Expected: [1, 2, 3, 4, 5], Actual: [2, 3, 4, 5, 6]
- Session 7779, Driver 4, Stint 3
  Expected: [1, 2, 3, 4], Actual: [7, 17, 18, 19]
- Session 7779, Driver 10, Stint 1
  Expected: [1, 2, 3], Actual: [9, 12, 13]
- Session 7779, Driver 10, Stint 2
  Expected: [1, 2, 3, 4, 5], Actual: [2, 12, 13, 14, 15]
- Session 7779, Driver 14, Stint 1
  Expected: [1, 2, 3, 4, 5], Actual: [11, 12, 13, 14, 15]
- Session 7779, Driver 14, Stint 2
  Expected: [2, 3, 4, 5, 6], Actual: [8, 11, 12, 13, 14]

## 8. Duplicate and Missing Records

- Laps duplicates: 0
- Clean laps duplicates: 0
- Stints duplicates: 0
- Stints with missing laps: 3731

### Missing laps samples:
- Session 7953, Driver 77, Stint 1: Expected 11, Got 0, Missing 11
- Session 7953, Driver 1, Stint 1: Expected 14, Got 0, Missing 14
- Session 7953, Driver 27, Stint 1: Expected 11, Got 0, Missing 11
- Session 7953, Driver 2, Stint 1: Expected 12, Got 0, Missing 12
- Session 7953, Driver 22, Stint 1: Expected 10, Got 0, Missing 10
- Session 7953, Driver 23, Stint 1: Expected 11, Got 0, Missing 11
- Session 7953, Driver 63, Stint 1: Expected 13, Got 0, Missing 13
- Session 7953, Driver 18, Stint 1: Expected 15, Got 0, Missing 15
- Session 7953, Driver 4, Stint 1: Expected 10, Got 0, Missing 10
- Session 7953, Driver 24, Stint 1: Expected 12, Got 0, Missing 12
- Session 7953, Driver 44, Stint 1: Expected 12, Got 0, Missing 12
- Session 7953, Driver 14, Stint 1: Expected 14, Got 0, Missing 14
- Session 7953, Driver 20, Stint 1: Expected 15, Got 0, Missing 15
- Session 7953, Driver 55, Stint 1: Expected 13, Got 0, Missing 13
- Session 7953, Driver 10, Stint 1: Expected 9, Got 0, Missing 9
- Session 7953, Driver 21, Stint 1: Expected 11, Got 0, Missing 11
- Session 7953, Driver 81, Stint 1: Expected 13, Got 0, Missing 13
- Session 7953, Driver 16, Stint 1: Expected 13, Got 0, Missing 13
- Session 7953, Driver 11, Stint 1: Expected 17, Got 0, Missing 17
- Session 7953, Driver 31, Stint 1: Expected 12, Got 0, Missing 12

---
*End of Stage 1 Inspection Report*
