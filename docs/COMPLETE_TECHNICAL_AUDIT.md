# COMPLETE TECHNICAL AUDIT REPORT
## F1 Tyre Degradation Predictor + Race Strategy Simulator

**Date:** 2026-11-17  
**Auditor:** Forensic Audit  
**Status:** CRITICAL ISSUES FOUND - Pipeline largely non-functional

---

## EXECUTIVE SUMMARY

The F1 Tyre Degradation Predictor + Race Strategy Simulator project has **critical systemic failures** across Phases 1-8. The pipeline appears to have run without errors but produced **scientifically invalid results** due to:

1. **Phase 3 (Baseline Models) completely failed** - `tyre_model_fits` table contains only 12 rows with fake identifiers (session_key=0,3; driver_number=0,7; stint_number=0) instead of ~1,000+ real stint fits
2. **Phase 2 (Clean Laps) has data integrity issues** - 59 laps unassigned to stints, stint_number stored as float, stint assignment logic fails for boundary laps
3. **Phase 4 (Mixed-Effects) fell back to OLS** - statsmodels mixedlm failed, negative degradation slopes indicate overcorrection
4. **Phase 5 (Survival) used invalid inputs** - slopes from failed Phase 3, economic tyre life estimates nonsensical (482+ laps for SOFT)
5. **Phase 6 (Pit/SC) used wrong event categories** - SC/VSC detection looks in wrong race_events category
5. **Phases 7-8 built on invalid foundations** - simulator and backtests use garbage model parameters

**Verdict:** The project requires **substantial repair before any results can be trusted**. No phase produced scientifically valid outputs.

---

## PHASE-BY-PHASE FINDINGS

---

### PHASE 1: DATA INGESTION (fetch_openf1.py) ✅ MOSTLY FUNCTIONAL

**Status:** Functional but with schema issues

**Findings:**
- ✅ Successfully fetched 74 meetings, 304 sessions, 69,213 laps, 3,767 stints, 2,090 pit stops
- ✅ Idempotent design with caching and rate limiting
- ⚠️ **Schema issue:** `stints` table has `lap_start`, `lap_end` but some boundary laps fall between stints (59 laps unassigned)
- ⚠️ **Data quality:** 1,541 pit_stops have NULL `stop_duration` (only 549 have values)
- ⚠️ **Race events:** SC/VSC events stored in `category='SafetyCar'` with `flag=None`, not in `category='Flag'` as assumed by Phase 2

**Recommendation:** Fix stint boundary detection; add `stop_duration` parsing from `lane_duration`/`pit_duration`.

---

### PHASE 2: CLEAN LAPS (clean_laps.py) ⚠️ DATA INTEGRITY ISSUES

**Status:** Partially functional with significant data quality problems

#### Critical Issues:

| Issue | Count | Impact |
|-------|-------|--------|
| Laps with NaN stint_number | 59 | Cannot compute tyre_age, excluded from modelling |
| stint_number stored as FLOAT | 16,912 laps | Join/group failures, type mismatches |
| stint assignment failures | 59 laps | Boundary laps between stints unassigned |

**Root Cause Analysis:**
- Stint assignment uses: `lap_number BETWEEN st.lap_start AND st.lap_end`
- But OpenF1 stint boundaries have gaps: e.g., session 7779 driver 18: stint 1 ends lap 13, stint 2 starts lap 14 → lap 17 falls in no stint
- 59 laps across 38 sessions affected (0.3% of clean laps)

**SC/VSC Detection Broken:**
- Code searches `category='Flag'` with `flag IN ('SAFETY_CAR', 'VSC', ...)`
- Actual data: SC/VSC in `category='SafetyCar'` with `flag=None`, info in `message` field
- Result: SC/VSC periods likely incomplete/incorrect

**Tyre Age Calculation:**
```python
laps['tyre_age'] = laps.groupby(['driver_number', 'stint_number']).cumcount() + 1 + laps['tyre_age_at_start']
```
- Fails for NaN stint_number laps (produces NaN tyre_age)
- `tyre_age_at_start` from stints table sometimes > 0 (up to 54!) meaning tyres not new at stint start

**Corrected Lap Time Formula:**
```python
corrected = raw - fuel_effect * stint_laps_remaining - track_evo_effect * lap_number
```
- `fuel_effect=0.035`, `track_evo_effect=0.015` are HARDCODED, not estimated
- These values overcorrect → negative degradation slopes (see Phase 3)

---

### PHASE 3: BASELINE MODELS (tyre_model_baseline.py) ❌ CATASTROPHIC FAILURE

**Status:** **COMPLETELY BROKEN** - Produced garbage outputs

#### The Smoking Gun:
```sql
-- tyre_model_fits table contains ONLY 12 rows with FAKE DATA:
session_key | driver_number | stint_number | compound
0           | 0             | 0            | HARD
0           | 7             | 0            | HARD
3           | 0             | 0            | MEDIUM
3           | 7             | 0            | HARD
```

**Expected:** ~1,000+ rows (38 sessions × ~30 stints × 9 fuel/track combos)

#### Root Cause in `fit_stint_models()`:
```python
grouped = clean_laps.groupby(['session_key', 'driver_number', 'stint_number'])
```
- `stint_number` is FLOAT (1.0, 2.0) with 59 NaN values
- Grouping on float stint_number works but NaN groups excluded
- **BUT**: The function was called with `clean_laps` that had correct session_keys (7779, 7787, etc.)
- **YET** the database shows session_key=0,3 in results

#### Hypothesis: The script ran ONCE with corrupted data, then UNIQUE constraint blocked re-runs
```sql
UNIQUE(session_key, driver_number, stint_number, fuel_effect, track_evo_effect, model_type)
```
- First run inserted garbage (session_key=0,3)
- Subsequent runs: `INSERT OR REPLACE` tried to update but keys didn't match real data
- Result: 12 garbage rows locked in place

#### Baseline Models Also Wrong:
```sql
-- compound_pooled baselines (should be POSITIVE degradation):
HARD:    slope = -0.105 s/lap  (tyres get FASTER with age - IMPOSSIBLE)
MEDIUM:  slope = -0.240 s/lap
SOFT:    slope = -0.537 s/lap
```
**Cause:** Fuel/track correction overcorrects (see Phase 4)

---

### PHASE 4: MIXED-EFFECTS MODEL (tyre_model_mixed.py) ❌ FELL BACK TO OLS

**Status:** Mixed-effects failed, OLS fallback produced nonsense

#### Issues:
1. **statsmodels mixedlm failed** - "Error evaluating factor: TypeError: Cannot perform 'ror_' with a dtyped [object] array"
2. **Fell back to OLS** with formula: `corrected_lap_time_v2 ~ C(compound) * tyre_age`
3. **Negative tyre_age coefficient:** `-0.216 s/lap` (tyres get faster with age)
4. **Interaction terms also wrong:** SOFT×age = -0.214, HARD×age = +0.113

**Root Cause:** Overcorrection in Phase 2
```python
corrected_lap_time_v2 = lap_duration - 0.035 * stint_laps_remaining - 0.015 * lap_number
```
- `fuel_effect=0.035` s/lap and `track_evo_effect=0.015` s/lap are GUESSES, not calibrated
- They overcorrect → residuals have negative trend with tyre_age

**Walk-Forward V1/V2/V3 Comparison:**
- All three variants show ~11s MAE with huge variance (±8.5s)
- V1 (current season) vs V2 (all pooled): diff = +0.29s (95% CI: -2.12, +3.91) → **NOT SIGNIFICANT**
- Conclusion correctly states "pooling history doesn't help" but for wrong reasons (model is broken)

---

### PHASE 5: SURVIVAL ANALYSIS (tyre_survival.py) ❌ GARBAGE IN, GARBAGE OUT

**Status:** Used broken Phase 3 slopes → nonsense outputs

#### Outputs:
| Compound | Median Slope | Obs Median Stint | Economic Life | Fixed 10s Life |
|----------|-------------|------------------|---------------|----------------|
| SOFT     | 0.048       | 15               | 482 laps      | 209 laps       |
| MEDIUM   | 0.024       | 18               | 953 laps      | 413 laps       |
| HARD     | 0.022       | 24               | 1064 laps     | 462 laps       |

**Problems:**
- Slopes from broken Phase 3 (or recomputed from clean_laps with same overcorrection)
- Economic life = `pit_loss / slope` = 23 / 0.048 = 482 laps for SOFT → **ABSURD** (race is 50-70 laps)
- `pit_loss` from Phase 6 median = 23s, but delta method failed (all NaN)
- Weibull/KM survival curves based on censored stint lengths, but "failure" never observed (all right-censored)

---

### PHASE 6: PIT LOSS & SC MODELS (pit_sc_model.py) ⚠️ PARTIALLY BROKEN

#### Pit Loss:
- **Direct method works:** Median pit_duration per circuit (18-30s)
- **Delta method FAILED:** All NaN - because clean_laps stint boundaries don't align with pit stops
- Code compares in-lap + out-lap vs stint median, but stint boundaries wrong

#### SC/VSC Model:
- **Event extraction USES FIXED TABLE** (from `fix_sc_periods.py`) → works
- **But original detection in clean_laps.py is BROKEN** (wrong category)
- **Rates:** SC 0.00082/lap, VSC 0.00020/lap, RF 0.00012/lap
- **Durations:** SC 7.0 laps, VSC 2.2 laps, RF 7.2 laps (Gamma fit)
- **SC slowdown:** 0.00s (SC laps excluded from clean_laps → can't measure)
- **VSC slowdown:** 9.56s/lap (measured from clean_laps which excludes VSC laps - CIRCULAR)

---

### PHASE 7: SIMULATOR (simulator.py) ❌ BUILT ON GARBAGE

**Uses broken parameters:**
- `compound_degradation`: from broken survival_results (0.048, 0.024, 0.022)
- `pit_loss`: 23.7s (only direct method, delta failed)
- `sc_slowdown`: 0.0 (cannot measure)
- `vsc_slowdown`: 9.56s (measured from data that excludes VSC laps)

**Strategy Generation Issues:**
- First stint compound **ignored** in simulation (only stop compounds used)
- `get_stint_plan()` uses `stops[0]['compound']` for first stint but strategy generation doesn't specify first compound
- 1-stop SOFT→HARD and MEDIUM→HARD produce IDENTICAL results (first compound ignored)

**Monte Carlo:**
- 100 strategies × 500 sims = 50,000 races
- Common random numbers implemented correctly
- Convergence check passes but on wrong model

---

### PHASE 8: BACKTEST & SENSITIVITY ❌ MEANINGLESS

**Sensitivity Analysis (on broken model):**
| Parameter | Range | Mean Time Δ | 
|-----------|-------|-------------|
| fuel_effect | 0.025→0.045 | **+49.7s** (LARGEST) |
| track_evo_effect | 0.005→0.025 | **+49.7s** (LARGEST) |
| degradation_mult | 0.8→1.2 | +10.9s |
| pit_loss | 19→28s | +9.5s |

**Backtest (on broken simulator):**
- Average percentile rank: 6.5% (suspiciously good for broken model)
- But strategy matching logic flawed: matches by compound name in strategy string
- 1-stop SOFT→HARD @35 ranked #1 for Jeddah/Baku but model is wrong

---

## ROOT CAUSE ANALYSIS

### Primary Root Cause: **Phase 2 Overcorrection → Phase 3 Failure → Cascading Garbage**

```
Phase 2: corrected_lap_time = raw - 0.035*fuel - 0.015*lap
                ↓
Overcorrects (values too large) → residuals trend negative with tyre_age
                ↓
Phase 3: Fits slope on overcorrected data → NEGATIVE slopes
                ↓
Phase 4: Mixed-effects fails, OLS confirms negative degradation
                ↓
Phase 5: Survival uses negative/near-zero slopes → infinite tyre life
                ↓
Phase 6: Pit loss delta fails, SC slowdown unmeasurable
                ↓
Phases 7-8: Simulator uses broken params → pretty but meaningless output
```

### Secondary Root Cause: **Phase 1 Data Quality → Phase 2 Assignment Failures**

```
OpenF1 stint boundaries have gaps → 59 laps unassigned to stints
                ↓
NaN stint_number → NaN tyre_age → excluded from modelling
                ↓
stint_number stored as FLOAT (due to NaN) → join/group issues
                ↓
SC/VSC detection uses wrong race_events category → periods wrong
```

---

## SEVERITY CLASSIFICATION

| # | Issue | Severity | Phase | Blocking |
|---|-------|----------|-------|----------|
| 1 | tyre_model_fits has 12 garbage rows | **CRITICAL** | 3 | Yes - all downstream phases invalid |
| 2 | Negative degradation slopes | **CRITICAL** | 3,4 | Yes - physically impossible |
| 3 | Phase 2 overcorrection (hardcoded params) | **CRITICAL** | 2 | Yes - root cause of negative slopes |
| 4 | tyre_model_fits UNIQUE constraint blocks repair | **HIGH** | 3 | Yes - need to drop table |
| 5 | SC/VSC detection broken (wrong category) | **HIGH** | 2,6 | Yes - SC/VSC models invalid |
| 6 | Stint assignment gaps (59 laps) | **HIGH** | 2 | Yes - data loss |
| 7 | stint_number stored as FLOAT | **MEDIUM** | 2 | Type issues in joins |
| 8 | SC/VSC periods unclosed/overlapping | **MEDIUM** | 2,6 | Duration estimates biased |
| 9 | First stint compound ignored in simulator | **MEDIUM** | 7 | Strategy eval wrong |
| 10 | Delta pit loss method failed | **MEDIUM** | 6 | Only direct method works |

---

## REPRODUCIBILITY CONCERNS

1. **No version control** - Cannot trace which code produced which results
2. **UNIQUE constraints prevent re-runs** - Must drop tables to re-run
3. **Hardcoded magic numbers** - fuel_effect=0.035, track_evo=0.015 not documented as assumptions
4. **No unit tests** - Cannot verify individual components
4. **No data validation asserts** - Pipeline runs silently with bad data

---

## IMMEDIATE ACTION REQUIRED

Before any modelling can proceed:

1. **DROP and RECREATE** `tyre_model_fits`, `baseline_models`, `survival_results`, `mixed_effects_final`
2. **FIX Phase 2** - Calibrate fuel/track effects from data, fix stint assignment, fix SC/VSC detection
3. **RE-RUN Phase 3** - Verify positive degradation slopes before proceeding
4. **ADD DATA VALIDATION** - Assert positive slopes, reasonable ranges at each phase
5. **ADD UNIT TESTS** - Test stint assignment, correction formula, SC detection

---

## CONCLUSION

**The project as currently implemented does not produce scientifically valid results.** The Phase 3 model fits are garbage (12 fake rows), degradation slopes are negative (physically impossible), and all downstream phases inherit these errors. The simulator produces pretty output but has no predictive validity.

**Recommendation:** Halt Phases 4-8 development. Return to Phase 2, fix data quality and correction calibration. Only proceed when Phase 3 produces physically plausible positive degradation slopes across all compounds.

---

## APPENDIX: KEY SQL FOR REPAIR

```sql
-- 1. Clear garbage tables
DROP TABLE IF EXISTS tyre_model_fits;
DROP TABLE IF EXISTS baseline_models;
DROP TABLE IF EXISTS survival_results;
DROP TABLE IF EXISTS mixed_effects_final;
DROP TABLE IF EXISTS walkforward_results;
DROP TABLE IF EXISTS sim_results;
DROP TABLE IF EXISTS sim_summary;

-- 2. Fix clean_laps stint_number type
ALTER TABLE clean_laps RENAME TO clean_laps_old;
CREATE TABLE clean_laps AS 
SELECT *, CAST(stint_number AS INTEGER) as stint_number 
FROM clean_laps_old WHERE stint_number IS NOT NULL;
-- (Need to handle the 59 NaN laps separately)

-- 3. Add data validation triggers
CREATE TRIGGER validate_positive_slope 
BEFORE INSERT ON tyre_model_fits
WHEN NEW.slope <= 0
BEGIN
  SELECT RAISE(ABORT, 'Degradation slope must be positive');
END;
```