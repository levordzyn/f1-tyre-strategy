# STAGE 1 REPAIR PLAN
## Database Forensic Repair - Detailed Implementation Plan

**Based on:** DATA_QUALITY_REPORT_V2.md  
**Date:** 2026-11-17  
**Status:** READY FOR IMPLEMENTATION

---

## REPAIR PRIORITIES (Critical → High → Medium)

| Priority | Issue | Files to Fix |
|----------|-------|--------------|
| **CRITICAL** | Tyre age calculation completely wrong | `clean_laps.py` |
| **CRITICAL** | Stint-lap reconciliation broken (3,731 stints with 0 laps) | `fetch_openf1.py`, `clean_laps.py` |
| **CRITICAL** | SC/VSC detection uses wrong category | `clean_laps.py` |
| **CRITICAL** | Correction formula sign wrong | `clean_laps.py` |
| **HIGH** | `stint_number` dtype issues | Database schema |
| **HIGH** | Missing laps in `laps` table for many stints | `fetch_openf1.py` |
| **MEDIUM** | 1,076 stints with `tyre_age_at_start > 0` (reused tyres) | `clean_laps.py` |
| **MEDIUM** | Unclosed SC/VSC periods (28) | `clean_laps.py` |

---

## DETAILED REPAIR SPECIFICATIONS

---

### REPAIR 1: Fix Stint-Lap Reconciliation (Root Cause of Missing Laps)

**Problem:** 3,731 stints have 0 laps in the `laps` table. The `fetch_openf1.py` fetches laps and stints separately but they don't align.

**Root Cause Analysis:**
- OpenF1 `/laps` endpoint returns laps for the session
- OpenF1 `/stints` endpoint returns stint boundaries
- But the stint boundaries from `/stints` don't match the lap numbers in `/laps` for some sessions
- Example: Session 7953 (Sakhir 2023) - all 20 drivers have stint 1 with 0 laps in `laps` table

**Repair Strategy:**

1. **Add validation during fetch** - after inserting laps and stints, verify alignment
2. **Add stint-boundary reconciliation** - if stint boundaries don't match lap data, adjust stint boundaries to match actual lap data
3. **Log mismatches** for manual review

**Implementation in `fetch_openf1.py`:**

```python
def validate_and_reconcile_stints(session_key: int, meeting_key: int):
    """After inserting laps and stints, verify and fix alignment."""
    con = sqlite3.connect(DB_PATH)
    
    # Get actual lap range per driver from laps table
    actual_laps = pd.read_sql("""
        SELECT driver_number, MIN(lap_number) as min_lap, MAX(lap_number) as max_lap, COUNT(*) as cnt
        FROM laps WHERE session_key = ?
        GROUP BY driver_number
    """, con, params=(session_key,))
    
    # Get stint boundaries from stints table
    stint_bounds = pd.read_sql("""
        SELECT driver_number, stint_number, compound, lap_start, lap_end, tyre_age_at_start
        FROM stints WHERE session_key = ?
        ORDER BY driver_number, stint_number
    """, con, params=(session_key,))
    
    # Check alignment and fix if needed
    for _, driver_laps in actual_laps.iterrows():
        driver = driver_laps['driver_number']
        min_lap = driver_laps['min_lap']
        max_lap = driver_laps['max_lap']
        
        driver_stints = stint_bounds[stint_bounds['driver_number'] == driver]
        
        if driver_stints.empty:
            continue
            
        # Check if stint boundaries cover all laps
        stint_min = driver_stints['lap_start'].min()
        stint_max = driver_stints['lap_end'].max()
        
        if stint_min > min_lap or stint_max < max_lap:
            print(f"  ⚠️ Session {session_key}, Driver {driver}: Stint boundaries ({stint_min}-{stint_max}) don't cover laps ({min_lap}-{max_lap})")
            # Fix: Extend first stint to min_lap, last stint to max_lap
            # Or: Re-fetch stints with correct boundaries
            
    con.close()
```

**Add to `fetch_all_races()` after inserting stints for each session:**

```python
# After inserting stints for a session
validate_and_reconcile_stints(session_key, meeting_key)
```

---

### REPAIR 2: Fix Tyre Age Calculation

**Problem:** `tyre_age` in `clean_laps` doesn't match `cumcount + tyre_age_at_start`. The calculation uses wrong lap numbers because stint assignment is broken.

**Current Code (Broken):**
```python
# In clean_laps.py, clean_session():
laps['tyre_age'] = laps.groupby(['driver_number', 'stint_number']).cumcount() + 1 + laps['tyre_age_at_start']
```

**Root Cause:** 
1. `stint_number` assignment fails for boundary laps (59 laps have NaN stint_number)
2. `laps` table missing data for many stints (3,731 stints with 0 laps)
3. `stint_number` is FLOAT due to NaN, causing groupby issues

**Repair Steps:**

1. **Fix stint assignment FIRST** (Repair 1)
2. **Then fix tyre_age calculation:**

```python
def compute_tyre_age(laps: pd.DataFrame) -> pd.DataFrame:
    """Compute tyre_age correctly with proper stint assignment."""
    # Ensure stint_number is Int64 (nullable integer)
    laps['stint_number'] = pd.to_numeric(laps['stint_number'], errors='coerce').astype('Int64')
    
    # For laps with NaN stint_number, try to infer from lap_number and stint boundaries
    # ... inference logic ...
    
    # Now compute tyre_age
    laps['tyre_age'] = (
        laps.groupby(['driver_number', 'stint_number']).cumcount() + 1 
        + laps['tyre_age_at_start']
    ).astype('Int64')
    
    # Validate
    for (driver, stint), group in laps.groupby(['driver_number', 'stint_number']):
        expected = np.arange(1, len(group)+1) + group['tyre_age_at_start'].iloc[0]
        actual = group['tyre_age'].values
        if not np.allclose(expected, actual, equal_nan=True):
            raise ValueError(f"Tyre age mismatch: driver={driver}, stint={stint}")
    
    return laps
```

---

### REPAIR 3: Fix SC/VSC Detection

**Problem:** Phase 2 searches `category='Flag'` for `flag='SAFETY_CAR'`, but actual data is in `category='SafetyCar'` with `flag=None` and info in `message` field.

**Current Code (Broken):**
```python
# In clean_laps.py build_sc_vsc_periods():
flag_events = events[events['category'] == 'Flag'].copy()
# ... checks flag == 'SAFETY_CAR', 'VSC', etc.
```

**Correct Data Location:**
- `category='SafetyCar'` with messages:
  - "SAFETY CAR DEPLOYED" (65 occurrences)
  - "SAFETY CAR IN THIS LAP" (56 occurrences)
  - "VIRTUAL SAFETY CAR DEPLOYED" (38)
  - "VIRTUAL SAFETY CAR ENDING" (28)

**Repair in `clean_laps.py`:**

```python
def build_sc_vsc_periods(events: pd.DataFrame) -> List[Tuple[int, int, str]]:
    """Build SC/VSC/RF periods from race_events."""
    periods = []
    
    # Get SafetyCar category events (actual SC/VSC data)
    sc_events = events[events['category'] == 'SafetyCar'].copy()
    sc_events = sc_events.sort_values('date')
    
    # Track active periods
    active_sc = None
    active_vsc = None
    
    for _, row in sc_events.iterrows():
        msg = row['message']
        lap = row['lap_number']
        date = row['date']
        
        if pd.isna(lap):
            continue
        lap = int(lap)
        
        # Safety Car deployment
        if 'SAFETY CAR DEPLOYED' in msg and not active_sc:
            active_sc = {'lap': lap, 'date': date}
        # Safety Car ending (multiple message types)
        elif ('SAFETY CAR IN THIS LAP' in msg or 'SAFETY CAR WILL ENTER PITS' in msg) and active_sc:
            periods.append((active_sc['lap'], lap, 'SC', active_sc['date'], date))
            active_sc = None
        # VSC deployment
        elif 'VIRTUAL SAFETY CAR DEPLOYED' in msg and not active_vsc:
            active_vsc = {'lap': lap, 'date': date}
        # VSC ending
        elif 'VIRTUAL SAFETY CAR ENDING' in msg and active_vsc:
            periods.append((active_vsc['lap'], lap, 'VSC', active_vsc['date'], date))
            active_vsc = None
        # Red Flag from Flag category
        elif row['category'] == 'Flag' and row['flag'] == 'RED' and not active_rf:
            # ... handle RF
            pass
    
    # Close any open periods at race end
    max_lap = ...  # get from data
    if active_sc:
        periods.append((active_sc['lap'], max_lap, 'SC', active_sc['date'], None))
    if active_vsc:
        periods.append((active_vsc['lap'], max_lap, 'VSC', active_vsc['date'], None))
    
    return periods
```

---

### REPAIR 4: Fix Correction Formula Sign

**Problem:** Current formula overcorrects (subtracts positive values), making residuals trend negative with tyre_age.

**Current (WRONG):**
```python
def compute_corrected_lap_time(row, fuel_effect, track_evo_effect, stint_laps_remaining, race_lap_number):
    raw = row['lap_duration']
    return raw - fuel_effect * stint_laps_remaining - track_evo_effect * race_lap_number
```

**Physics:**
- Fuel burn: car gets LIGHTER → lap time DECREASES (negative contribution to raw time)
- Track evolution: track gets faster → lap time DECREASES (negative contribution)
- To get "base + degradation", we must ADD these effects back

**Correct Formula:**
```python
def compute_corrected_lap_time(row, fuel_effect, track_evo_effect, 
                                stint_length, stint_laps_remaining, lap_number):
    """
    corrected = raw + fuel_effect * fuel_burned + track_evo * laps_completed
    """
    raw = row['lap_duration']
    if pd.isna(raw):
        return np.nan
    
    fuel_burned = stint_length - stint_laps_remaining  # laps completed in stint
    laps_completed = lap_number - 1  # laps completed in race
    
    # Both effects make raw time SMALLER (faster), so we ADD them back
    return raw + fuel_effect * fuel_burned + track_evo_effect * laps_completed
```

**Calibration of fuel_effect and track_evo_effect:**
- Don't hardcode. Estimate from data:
  - `fuel_effect`: ~0.035 s/lap per kg × ~1.5 kg/lap ≈ 0.05-0.07 s/lap total
  - `track_evo_effect`: 0.005-0.025 s/lap (circuit dependent)
- Estimate per stint using regression with `fuel_burned` and `lap_number` as covariates

---

### REPAIR 5: Fix Database Schema Issues

**Problem:** `stint_number` in `clean_laps` is FLOAT (due to NaN), should be Int64 nullable.

**Fix:**
```sql
-- Backup first
CREATE TABLE clean_laps_fixed AS 
SELECT 
    *,
    CASE WHEN stint_number IS NOT NULL THEN CAST(stint_number AS INTEGER) END as stint_number_fixed
FROM clean_laps;

-- Verify
SELECT COUNT(*) FROM clean_laps_fixed WHERE stint_number_fixed IS NULL;
-- Should be 0 after stint assignment fix

-- Replace
DROP TABLE clean_laps;
ALTER TABLE clean_laps_fixed RENAME TO clean_laps;
-- Recreate indexes
```

---

### REPAIR 6: Handle Reused Tyres (`tyre_age_at_start > 0`)

**Problem:** 1,076 stints start with `tyre_age_at_start > 0` (up to 54). These are reused tyre sets.

**Fix:** 
- Don't force `tyre_age_at_start = 0`
- Track cumulative tyre age across stints for same tyre set
- Requires linking stints by tyre set ID (not available in OpenF1)

**Interim Solution:**
```python
# In clean_laps.py, during stint assignment:
# If stint_number > 1 and compound matches previous stint for same driver,
# AND tyre_age_at_start > 0, this is likely a reused tyre set.
# Option: Track cumulative tyre age across such stints.
# For now: Accept tyre_age_at_start as-is, don't reset to 0.
```

---

### REPAIR 7: Fix Unclosed SC/VSC Periods

**Problem:** 28 periods have `date_end = NULL`.

**Fix:** Close at race end (max lap number for that session):
```python
# In build_sc_vsc_periods(), after building periods:
max_lap = laps['lap_number'].max()
for p in periods:
    if p['date_end'] is None:
        p['lap_end'] = max_lap
        p['date_end'] = session_end_date  # from sessions table
```

---

## IMPLEMENTATION ORDER

### Phase 1A: Database Repairs (No Code Changes)
1. Backup database: `cp tyre.db tyre_backup_20261117.db`
2. Fix `clean_laps` table: `stint_number` type, remove garbage model tables
2. Verify `laps` table has data for all stints

### Phase 1B: Fix `fetch_openf1.py`
1. Add stint-lap reconciliation after insert
2. Log mismatches for review

### Phase 1C: Fix `clean_laps.py`
1. Fix SC/VSC detection (use SafetyCar category)
2. Fix stint assignment (handle boundary laps)
3. Fix tyre_age calculation
4. Fix correction formula sign
5. Add validation asserts

### Phase 1D: Validation
1. Re-run Phase 1 fetch (idempotent)
2. Re-run Phase 2 clean
3. Verify:
   - Zero NaN stint_number
   - All corrected_trend > 0 (or at least not systematically negative)
   - SC/VSC periods detected
   - Tyre age calculation passes validation

---

## VALIDATION GATES (Must Pass Before Stage 2)

| Gate | Criterion | Test |
|------|-----------|------|
| G1 | Zero NaN stint_number in clean_laps | `assert clean_laps['stint_number'].notna().all()` |
| G2 | stint_number dtype = Int64 | `assert clean_laps['stint_number'].dtype == 'Int64'` |
| G3 | All stints have ≥1 lap in laps table | `assert all stints covered` |
| G4 | Corrected lap time trends ≥ 0 for most stints | `median(corrected_trend) > -0.001` |
| G5 | SC/VSC periods detected | `len(sc_periods) > 50` with SC/VSC types |
| G6 | Tyre age calculation correct | `assert all(cumcount + tas == tyre_age)` |
| G7 | No missing laps in stints | `assert stints_with_missing_laps == 0` |

---

## ROLLBACK PROCEDURE

If any repair causes regression:
```bash
# Restore database
cp tyre_backup_20261117.db tyre.db

# Revert code changes
git checkout -- fetch_openf1.py clean_laps.py
```

---

## ESTIMATED EFFORT

| Repair | Est. Time | Dependencies |
|--------|-----------|--------------|
| 1: Stint-lap reconciliation | 2-3 hrs | fetch_openf1.py |
| 2: Tyre age calculation | 1 hr | clean_laps.py (after Repair 1) |
| 3: SC/VSC detection | 1 hr | clean_laps.py |
| 4: Correction formula sign | 1 hr | clean_laps.py |
| 5: Database schema fix | 30 min | SQL |
| 6: Reused tyres handling | 1 hr | clean_laps.py |
| 7: Unclosed periods | 30 min | clean_laps.py |
| **Validation & Testing** | **2 hrs** | All |

**Total: ~8-10 hours**

---

## NEXT STEPS

1. **Review this plan** - Confirm approach for each repair
2. **Approve backup** - I'll create `tyre_backup_20261117.db`
3. **Start with Repair 1** - Fix stint-lap reconciliation in `fetch_openf1.py`
4. **Iterate** - Test each repair before moving to next

**Ready to begin?** If approved, I'll start with database backup and Repair 1.