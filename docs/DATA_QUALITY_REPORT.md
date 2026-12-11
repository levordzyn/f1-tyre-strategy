# DATA QUALITY REPORT
## F1 Tyre Degradation Predictor + Race Strategy Simulator

**Date:** 2026-11-17  
**Scope:** All tables in `tyre.db`  
**Method:** Automated queries + manual inspection

---

## 1. TABLE INVENTORY & ROW COUNTS

| Table | Rows | Status |
|-------|------|--------|
| **Raw Layer** |
| meetings | 74 | ✅ |
| sessions | 304 | ✅ |
| drivers | 1,436 | ✅ |
| laps | 69,213 | ✅ |
| stints | 3,767 | ⚠️ Boundary gaps |
| pit_stops | 2,090 | ⚠️ 1,541 NULL stop_duration |
| race_events | 7,849 | ⚠️ SC/VSC in wrong category |
| weather | 10,434 | ✅ |
| intervals | 1,467,500 | ✅ |
| positions | 30,960 | ✅ |
| **Clean Layer** |
| clean_laps | 16,971 | ❌ 59 NaN stint_number |
| lap_exclusions | 27,069 | ✅ |
| sc_periods | 79 | ❌ Unclosed, overlapping |
| **Model Layer** |
| tyre_model_fits | 12 | ❌ **GARBAGE DATA** |
| baseline_models | 8,457 | ❌ Negative slopes |
| survival_results | 3 | ❌ Based on garbage |
| mixed_effects_final | 6 | ❌ OLS fallback |
| walkforward_results | 111 | ❌ Based on broken model |
| **Simulation Layer** |
| pit_loss_model | 24 | ⚠️ Delta method failed |
| sc_vsc_model | 21 | ⚠️ Circular VSC slowdown |
| sim_results | ~50,000 | ❌ Built on garbage |
| sim_summary | 100 | ❌ Built on garbage |

---

## 2. RAW LAYER DETAILED FINDINGS

### 2.1 meetings (74 rows)
- ✅ Complete: 24 (2023) + 25 (2024) + 25 (2025)
- ✅ All have circuit_short_name, date_start/end, year

### 2.2 sessions (304 rows)
- Race/Sprint sessions: 73
- ⚠️ No `total_laps` column - computed from laps table

### 2.3 laps (69,213 rows)
- ✅ All expected columns present
- ✅ `lap_duration` has some NULLs (lap 1, in/out laps)
- ✅ Sector times available

### 2.4 stints (3,767 rows)
| Compound | Count | % |
|----------|-------|---|
| MEDIUM | 1,488 | 39.5% |
| HARD | 1,251 | 33.2% |
| SOFT | 619 | 16.4% |
| INTERMEDIATE | 375 | 10.0% |
| WET | 32 | 0.8% |
| UNKNOWN | 2 | 0.1% |

**Critical Issue: `tyre_age_at_start` distribution**
- 2,691 stints start at age 0 (correct - new tyres)
- 1,076 stints start at age > 0 (tyres already used!)
- Max `tyre_age_at_start` = 54 (driver reused tyres from previous stint?)
- **Impact:** Model assumes tyre_age starts at 1 for each stint

**Stint Boundary Gaps:**
- Session 7779, driver 18: stint 1 ends lap 13, stint 2 starts lap 14
- Lap 17 falls in NO stint → NaN stint_number in clean_laps

### 2.5 pit_stops (2,090 rows)
| Field | Non-null | Null | Mean | Median | Max |
|-------|----------|------|------|--------|-----|
| pit_duration | 2,090 | 0 | 108.9s | 23.4s | 2,486s |
| lane_duration | 2,090 | 0 | 108.9s | 23.4s | 2,486s |
| stop_duration | 549 | 1,541 | 3.7s | 2.7s | 38.3s |

- ⚠️ `pit_duration` = `lane_duration` (identical) - likely same field
- ⚠️ 74% missing `stop_duration` (stationary time)

### 2.6 race_events (7,849 rows)
**Flag Category (what Phase 2 expects):**
| Flag | Count |
|------|-------|
| BLUE | 1,669 |
| CLEAR | 867 |
| YELLOW | 391 |
| DOUBLE YELLOW | 356 |
| GREEN | 190 |
| BLACK AND WHITE | 115 |
| CHEQUERED | 94 |
| RED | 17 |

**SafetyCar Category (actual SC/VSC data):**
| Message | Count |
|---------|-------|
| SAFETY CAR DEPLOYED | 65 |
| SAFETY CAR IN THIS LAP | 56 |
| VIRTUAL SAFETY CAR DEPLOYED | 38 |
| VIRTUAL SAFETY CAR ENDING | 28 |
| SAFETY CAR THROUGH THE PIT LANE | 6 |

**❌ Phase 2 looks in wrong category!** Phase 2 searches `category='Flag'` for `flag='SAFETY_CAR'` but actual SC/VSC data is in `category='SafetyCar'` with `flag=None`.

### 2.7 intervals (1,467,500 rows)
- ~20,000 intervals per race
- Fields: `date`, `driver_number`, `interval` (gap to car ahead), `gap_to_leader`
- ✅ Sufficient resolution for traffic detection

---

## 3. CLEAN LAYER DETAILED FINDINGS

### 3.1 clean_laps (16,971 rows)
| Metric | Value |
|--------|-------|
| Total laps | 16,971 |
| Sessions covered | 38/73 (52%) |
| Laps with corrected_lap_time | 16,971 (100%) |
| Laps with NaN stint_number | **59 (0.35%)** |
| stint_number dtype | **FLOAT** (due to NaN) |

**By Compound:**
| Compound | Laps | Mean corrected | Std |
|----------|------|----------------|-----|
| HARD | 9,229 | 87.25s | 9.22s |
| MEDIUM | 5,574 | 86.62s | 11.44s |
| SOFT | 2,108 | 85.97s | 13.56s |

**Exclusion Breakdown (lap_exclusions - 27,069 rows):**
| Code | Count | % of Raw |
|------|-------|----------|
| TRAF (traffic) | 15,762 | 58% |
| OUTL (outlier) | 5,588 | 21% |
| WET | 2,533 | 9% |
| OUT (out-lap) | 1,311 | 5% |
| IN (in-lap) | 1,068 | 4% |
| L1 (lap 1) | 776 | 3% |
| RF (red flag) | 16 | 0.1% |
| SHORT | 15 | 0.05% |

**Note:** No SC/VSC exclusions recorded - because detection broken.

### 3.2 sc_periods (79 rows)
| Type | Count | Mean Duration | Unclosed (date_end NULL) |
|------|-------|---------------|--------------------------|
| SC | 57 | 7.0 laps | 28 (49%) |
| VSC | 14 | 2.2 laps | 7 (50%) |
| RF | 8 | 7.2 laps | 8 (100%) |

**Issues:**
- 43 periods have `date_end = NULL` (unclosed)
- Some overlapping periods (e.g., session 7787: SC 1-3, SC 7-54, VSC 18-19)
- Red Flag periods often span entire race remainder

---

## 4. MODEL LAYER DETAILED FINDINGS

### 4.1 tyre_model_fits (12 rows) - **CATASTROPHIC FAILURE**

```sql
-- ACTUAL CONTENT:
session_key | driver_number | stint_number | compound | fuel | track | slope
0           | 0             | 0            | HARD     | 0.025| 0.005 | 0.025
0           | 7             | 0            | HARD     | 0.025| 0.005 | -0.049
3           | 0             | 0            | MEDIUM   | 0.025| 0.005 | -0.048
3           | 7             | 0            | HARD     | 0.025| 0.005 | -0.026
... (only 3 track_evo values, only fuel=0.025)
```

**Expected:** ~1,000 rows (38 sessions × ~30 stints × 9 combos)  
**Actual:** 12 rows with **fake identifiers** (session_key 0,3; driver 0,7; stint 0)

**Root Cause:** UNIQUE constraint blocked re-runs after first garbage run.

### 4.2 baseline_models (8,457 rows) - **NEGATIVE SLOPES**

| Baseline Type | Count |
|---------------|-------|
| constant_pace | 4,224 |
| recent_3_laps | 4,224 |
| compound_pooled | 9 |

**Compound Pooled Slopes (PHYSICALLY IMPOSSIBLE):**
| Compound | Slope (s/lap) | Interpretation |
|----------|---------------|----------------|
| HARD | -0.105 | Tyres get **faster** with age |
| MEDIUM | -0.240 | Tyres get **faster** with age |
| SOFT | -0.537 | Tyres get **faster** with age |

**Cause:** Phase 2 overcorrection (fuel=0.035, track=0.015 too large)

### 4.3 mixed_effects_final (6 rows) - **OLS FALLBACK**
- statsmodels mixedlm failed: "Error evaluating factor: TypeError"
- Fell back to OLS: `corrected_lap_time_v2 ~ C(compound) * tyre_age`
- Coefficients:
  - Intercept (MEDIUM, age=0): 89.62s
  - HARD vs MEDIUM: -0.52s
  - SOFT vs MEDIUM: +1.39s
  - tyre_age (MEDIUM): **-0.216 s/lap** (negative!)
  - HARD×age: +0.113
  - SOFT×age: -0.214

### 4.4 walkforward_results (111 rows)
- V1 (current season): MAE 11.42 ± 8.48
- V2 (all pooled): MAE 11.14 ± 8.48
- V3 (recency): MAE 11.14 ± 8.48
- **All differences NOT significant** (CI includes 0)
- But model is OLS on broken data → meaningless

### 4.5 survival_results (3 rows) - **GARBAGE IN, GARBAGE OUT**

| Compound | Median Slope | Obs Median Stint | Economic Life | Fixed 10s Life |
|----------|--------------|------------------|---------------|----------------|
| SOFT | 0.048 | 15 | 482 laps | 209 laps |
| MEDIUM | 0.024 | 18 | 953 laps | 413 laps |
| HARD | 0.022 | 24 | 1064 laps | 462 laps |

**Economic Life = pit_loss / slope = 23 / 0.048 = 482 laps** → **ABSURD** (race = 50-70 laps)

---

## 5. SIMULATION LAYER FINDINGS

### 5.1 pit_loss_model (24 rows)
- Direct method: per-circuit median pit_duration (18-30s)
- Delta method: **ALL NaN** (stint boundaries don't align with pit stops)
- `pit_loss_best` = direct method only

### 5.2 sc_vsc_model (21 rows)
- SC rate: 0.00082/lap (57 events)
- VSC rate: 0.00020/lap (14 events)
- RF rate: 0.00012/lap (8 events)
- SC slowdown: 0.0s (SC laps excluded from clean_laps)
- VSC slowdown: 9.56s (measured from data that EXCLUDES VSC laps - CIRCULAR)

### 5.3 sim_results/sim_summary - **BUILT ON GARBAGE**
- 100 strategies × 500 sims = 50,000 races
- First stint compound **ignored** in simulation
- 1-stop SOFT→HARD and MEDIUM→HARD produce IDENTICAL results

---

## 6. DATA QUALITY SCORECARD

| Dimension | Score | Notes |
|-----------|-------|-------|
| **Completeness** | 3/10 | Model layer 99% garbage |
| **Accuracy** | 1/10 | Negative slopes, fake IDs |
| **Consistency** | 2/10 | Type mismatches, fake keys |
| **Timeliness** | 5/10 | 2023-2025 only, no 2026 |
| **Validity** | 1/10 | Negative degradation impossible |
| **Uniqueness** | 3/10 | Fake PKs in model tables |
| **OVERALL** | **1.8/10** | **CRITICAL FAILURE** |

---

## 7. RECOMMENDED FIXES PRIORITY ORDER

1. **DROP & RECREATE** all model tables (tyre_model_fits, baseline_models, survival_results, mixed_effects_final, walkforward_results, sim_results, sim_summary)
2. **FIX Phase 2:** 
   - Calibrate fuel/track effects from data (not hardcoded)
   - Fix stint assignment for boundary laps
   - Fix SC/VSC detection (use SafetyCar category)
   - Store stint_number as INTEGER (handle NaN separately)
3. **RE-RUN Phase 3** with validation asserts (slope > 0)
4. **RE-RUN Phase 4** with working mixed-effects or documented OLS
5. **RE-RUN Phase 5** with valid slopes
5. **RE-RUN Phase 6** with fixed SC/VSC detection
6. **RE-RUN Phases 7-8** with valid parameters
7. **ADD** data validation triggers, unit tests, re-run capability