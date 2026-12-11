# MODEL IMPROVEMENT PLAN
## F1 Tyre Degradation Predictor + Race Strategy Simulator

**Date:** 2026-11-17  
**Prerequisite:** Complete Technical Audit & Data Quality Report reviewed  
**Approach:** Systematic repair from Phase 2 upward, with validation at each step

---

## PHILOSOPHY

1. **Fix root causes, not symptoms** - The negative slopes originate from Phase 2 sign errors
2. **Validate at each phase** - No phase proceeds without passing validation gates
3. **Pre-register all changes** - Document what, why, before implementing
4. **Preserve provenance** - Keep original database, work on copy
5. **Test before trust** - Unit tests, permutation tests, calibration checks at each phase

---

## PHASE 2 REPAIR: CLEAN LAPS & CORRECTION CALIBRATION

### 2.1 Fix Stint Assignment (Boundary Laps)

**Problem:** 59 laps fall between stint boundaries (e.g., stint 1 ends lap 13, stint 2 starts lap 14 → lap 17 uncovered)

**Solution:** 
- Extend stint boundaries to cover all laps: `stint_n.end = stint_{n+1}.start - 1`
- For last stint: extend to race end
- For first stint: start at lap 1

**Implementation:** Modify `clean_laps.py` stint assignment logic:
```python
# After loading stints, fix boundaries
stints = stints.sort_values(['driver_number', 'stint_number'])
stints['lap_end_fixed'] = stints.groupby('driver_number')['lap_start'].shift(-1) - 1
stints.loc[stints['lap_end_fixed'].isna(), 'lap_end_fixed'] = max_lap
```

**Validation:** Zero laps with NaN stint_number after fix.

---

### 2.2 Fix SC/VSC Detection

**Problem:** Phase 2 searches `category='Flag'` but SC/VSC events are in `category='SafetyCar'`

**Fix:** Update `build_sc_vsc_periods()` to parse `category='SafetyCar'` messages:
```python
# Parse SafetyCar category events
safetycar_events = events[events['category'] == 'SafetyCar'].copy()
for _, row in safetycar_events.iterrows():
    msg = row['message']
    if 'SAFETY CAR DEPLOYED' in msg:
        # Start SC period
    elif 'SAFETY CAR IN THIS LAP' in msg:
        # End SC period
    elif 'VIRTUAL SAFETY CAR DEPLOYED' in msg:
        # Start VSC period
    elif 'VIRTUAL SAFETY CAR ENDING' in msg:
        # End VSC period
```

**Validation:** SC/VSC periods match manual inspection for 5 sample races.

---

### 2.3 Calibrate Fuel & Track Evolution Effects (CRITICAL)

**Current (WRONG):**
```python
corrected = raw - 0.035 * stint_laps_remaining - 0.015 * lap_number
```

**Physics-Based Approach:**

**Option A: Estimate from Stint-Level Fuel Data**
```
For each stint, we know:
- Lap times at different fuel loads (stint start vs end)
- Track evolution across race (compare same compound/age across stints)

Model: raw_time = base + deg_slope × tyre_age + β_fuel × fuel_mass + β_track × lap_num
```

**Implementation (Two-Stage):**
```python
# Stage 1: Per-stint fit with fuel & track as covariates
# Fuel mass at lap l = race_start_fuel - fuel_per_lap × (l - 1)
# Track evolution: smooth spline over lap number

# Stage 2: Pool stint estimates with mixed-effects
# β_fuel, β_track as fixed effects (shared across stints)
```

**Quick Calibration (Interim):**
Use literature values with uncertainty:
- `fuel_effect` = 0.035 ± 0.010 s/lap (per kg, ~1.5 kg/lap → 0.05-0.07 s/lap total)
- `track_evo_effect` = 0.015 ± 0.010 s/lap (highly circuit-dependent)

**Key Fix: CORRECT THE SIGN**
```python
# WRONG (current):
corrected = raw - fuel_effect * stint_laps_remaining - track_evo * lap_number

# CORRECT (fuel burn makes car faster, track evolution makes track faster):
corrected = raw + fuel_effect * (stint_length - stint_laps_remaining) + track_evo * (lap_number - 1)
# Or using fuel mass directly:
corrected = raw + fuel_effect * fuel_burned_so_far + track_evo * (lap_number - 1)
```

**Validation Gate:** All degradation slopes must be > 0 after re-run.

---

### 2.4 Fix Stint Number Type

**Problem:** `stint_number` stored as FLOAT due to NaN values

**Fix:** 
```python
# In clean_laps.py, after stint assignment:
laps['stint_number'] = pd.to_numeric(laps['stint_number'], errors='coerce').astype('Int64')
# Use nullable integer type (Int64) to preserve NaN as <NA>
```

**Schema Fix:**
```sql
ALTER TABLE clean_laps RENAME TO clean_laps_old;
CREATE TABLE clean_laps AS 
SELECT *, CAST(stint_number AS INTEGER) as stint_number 
FROM clean_laps_old WHERE stint_number IS NOT NULL;
-- Handle the 59 boundary laps separately (assign to nearest stint)
```

---

### 2.5 Fix Stint Boundary Assignment

**Problem:** 59 laps fall between stint boundaries

**Fix:** Extend stint boundaries to be contiguous
```python
# After loading stints from OpenF1:
stints = stints.sort_values(['session_key', 'driver_number', 'stint_number'])
max_lap = laps['lap_number'].max()

# Fix end boundaries
stints['lap_end_fixed'] = stints.groupby(['session_key', 'driver_number'])['lap_start'].shift(-1) - 1
stints.loc[stints['lap_end_fixed'].isna(), 'lap_end_fixed'] = max_lap

# Fix start boundaries (first stint starts at lap 1)
stints.loc[stints['stint_number'] == 1, 'lap_start_fixed'] = 1

# Use fixed boundaries for assignment
```

**Validation:** Zero laps with unassigned stint_number.

---

## PHASE 3 REPAIR: BASELINE MODELS WITH VALIDATION

### 3.1 Drop & Recreate Garbage Tables

```sql
DROP TABLE IF EXISTS tyre_model_fits;
DROP TABLE IF EXISTS baseline_models;
DROP TABLE IF EXISTS survival_results;
DROP TABLE IF EXISTS mixed_effects_final;
DROP TABLE IF EXISTS walkforward_results;
DROP TABLE IF EXISTS sim_results;
DROP TABLE IF EXISTS sim_summary;
```

### 3.2 Add Validation Constraints

```sql
CREATE TABLE tyre_model_fits (
    ...
    slope REAL CHECK (slope > 0 AND slope < 0.10),  -- Physical bounds
    intercept REAL CHECK (intercept > 60 AND intercept < 120),
    r2 REAL CHECK (r2 >= 0 AND r2 <= 1),
    ...
);
```

### 3.3 Calibrate Per-Stint Fits

**Changes to `tyre_model_baseline.py`:**
1. Use corrected `corrected_lap_time` from fixed Phase 2
2. Remove Huber penalty (`alpha=0`) or tune via cross-validation
3. Add validation asserts:
```python
assert all(slope > 0 for slope in slopes), "Negative degradation slope!"
assert all(0.005 < slope < 0.10 for slope in slopes), "Slope out of physical range!"
```

### 3.4 Baseline Comparisons

**Three baselines (pre-registered):**
1. **Constant pace:** Median lap time per stint
2. **Pooled linear:** `lap_time = α_c + β_c × tyre_age` per compound
3. **Recent 3-lap avg:** Mean of last 3 clean laps per stint

**Reporting:** Model must beat ALL three on MAE and interval coverage.

---

## PHASE 4 REPAIR: MIXED-EFFECTS & WALK-FORWARD

### 4.1 Fix Mixed-Effects Specification

**Problem:** statsmodels mixedlm formula syntax error

**Solution:** Use proper syntax or switch to Bayesian (PyMC) or `lme4` via `rpy2`

**Option A: Correct statsmodels syntax**
```python
# Correct syntax for multiple random effects
model = smf.mixedlm(
    "corrected_lap_time ~ C(compound) * tyre_age",
    df,
    groups=df["race_id"],
    re_formula="1",
    vc_formula={
        "driver": "0 + C(driver_id)",
        "stint": "0 + C(stint_id)"
    }
)
```

**Option B: Use PyMC (Bayesian) - more robust for small groups**
```python
import pymc as pm

with pm.Model() as model:
    # Priors
    β_compound = pm.Normal("β_compound", 0, 1, shape=n_compounds)
    β_age = pm.Normal("β_age", 0, 0.1)
    β_interaction = pm.Normal("β_interaction", 0, 0.05, shape=n_compounds)
    
    # Random effects
    σ_driver = pm.HalfNormal("σ_driver", 0.5)
    u_driver = pm.Normal("u_driver", 0, σ_driver, shape=n_drivers)
    
    σ_stint = pm.HalfNormal("σ_stint", 0.5)
    u_stint = pm.Normal("u_stint", 0, σ_stint, shape=n_stints)
    
    σ_race = pm.HalfNormal("σ_race", 0.5)
    u_race = pm.Normal("u_race", 0, σ_race, shape=n_races)
    
    # Likelihood
    μ = (β_compound[compound_idx] + β_age * tyre_age + 
         β_interaction[compound_idx] * tyre_age +
         u_driver[driver_idx] + u_stint[stint_idx] + u_race[race_idx])
    
    σ = pm.HalfNormal("σ", 1)
    pm.Normal("obs", μ, σ, observed=corrected_lap_time)
```

### 4.2 Walk-Forward Validation Protocol

**Pre-registered:**
- Train on races strictly before target race
- Test on target race only
- Variants: V1 (current season), V2 (all pooled), V3 (recency-weighted)
- Metrics: MAE, RMSE, 80% interval coverage
- Statistical test: Paired bootstrap CI for MAE differences

**Implementation:**
```python
def walk_forward_split(df, min_train_races=3):
    races = df.groupby('session_key').agg(
        date=('session_date', 'first'),
        year=('year', 'first')
    ).sort_values('date').reset_index()
    
    splits = []
    for i in range(min_train_races, len(races)):
        test_session = races.iloc[i]['session_key']
        train_sessions = races.iloc[:i]['session_key'].tolist()
        splits.append((train_sessions, test_session))
    return splits
```

### 4.3 Variant Definitions (Pre-Registered)

| Variant | Training Data | Weighting |
|---------|---------------|-----------|
| V1 | Current season only (races < target) | Equal |
| V2 | All seasons (2023-2025) | Equal |
| V3 | All seasons | Exponential, half-life = 365 days |

---

## PHASE 5 REPAIR: SURVIVAL ANALYSIS

### 5.1 Fix Censoring Model

**Current:** All stints right-censored at pit stop (team choice, not failure)

**Problem:** "Failure" (tyre end-of-life) never observed → unidentifiable

**Solution:** Interval censoring
- Stint end = team decision to pit
- True tyre life ∈ [stint_length, ∞) if no failure observed
- But we know degradation slope → can impute failure time

**Approach:**
1. Use degradation model to predict when slope × age = pit_loss / remaining_laps
2. This gives "predicted failure time" for each stint
3. Compare predicted vs observed stint end

### 5.2 Economic Tyre Life Formula

**Current (broken):**
```
tyre_life = pit_loss / degradation_slope
```

**Corrected:**
```
tyre_life = min{age: degradation_slope × age > pit_loss / remaining_laps}
```
Where `remaining_laps` = laps to race end at that age.

**Implementation:**
```python
def economic_tyre_life(slope, pit_loss, race_laps, current_lap):
    # Remaining laps if we pit now
    remaining = race_laps - current_lap
    # Fuel-adjusted pit loss
    pit_loss_adj = pit_loss - fuel_effect * remaining
    # Solve: slope * age = pit_loss_adj / remaining
    return pit_loss_adj / (slope * remaining) if slope > 0 else np.inf
```

### 5.3 Survival Estimation with Covariates

Use Cox PH or Weibull AFT with covariates:
```python
# Weibull AFT with covariates
from lifelines import WeibullAFTFitter

aft = WeibullAFTFitter()
aft.fit(df, duration_col='stint_length', event_col='event_observed',
        ancillary=True)  # allow shape to vary with covariates
```

---

## PHASE 6 REPAIR: PIT LOSS & SC/VSC

### 6.1 Fix Pit Loss Delta Method

**Problem:** Stint boundaries don't align with pit stops

**Fix:** Use pit stop data directly
```python
# For each pit stop, find in-lap (lap before pit) and out-lap (lap after pit)
# Compare to expected time from degradation model at that tyre age
expected_in = model.predict(tyre_age=stint_length, compound=old_compound)
expected_out = model.predict(tyre_age=1, compound=new_compound)
pit_loss = (in_lap_time + out_lap_time) - (expected_in + expected_out)
```

### 6.2 Fix SC/VSC Slowdown

**SC Slowdown:** Use RAW laps (not clean_laps) for SC laps
```python
sc_laps_raw = raw_laps[raw_laps['lap_number'].isin(sc_lap_numbers)]
sc_slowdown = sc_laps_raw['lap_duration'].median() - normal_laps.median()
```

**VSC Slowdown:** Use separate measurement (not from clean_laps which excludes VSC)
```python
# Use raw lap times during VSC periods vs adjacent normal laps
vsc_slowdown = raw_vsc_laps.median() - adjacent_normal_laps.median()
```

### 6.3 Circuit-Specific Models

**Pit Loss:** Per-circuit estimates with uncertainty
**SC/VSC Rates:** Per-circuit, per-year rates with Gamma priors

---

## PHASE 7 REPAIR: SIMULATOR

### 7.1 Fix Strategy Representation

```python
@dataclass
class Strategy:
    first_compound: str  # REQUIRED: compound for first stint
    stops: List[Dict]    # [{'lap': int, 'compound': str}, ...]
    
    def get_stint_plan(self, total_laps):
        stints = [{'compound': self.first_compound, 'laps': self.stops[0]['lap'] - 1}]
        for stop in self.stops:
            stints.append({'compound': stop['compound'], 'laps': ...})
        return stints
```

### 7.2 Fix Fuel Model

```python
# Fuel mass at lap l (decreasing)
fuel_mass = race_start_fuel - fuel_per_lap × (l - 1)
fuel_effect = fuel_sensitivity × (fuel_mass - min_fuel)  # Positive = slower when heavy

lap_time = base_pace + degradation + fuel_effect + track_evo + noise
```

### 7.3 Mandatory Compound Rule

```python
def validate_strategy(strategy, total_laps):
    compounds_used = set([strategy.first_compound] + [s['compound'] for s in strategy.stops])
    if len(compounds_used) < 2:
        return False  # Must use at least 2 compounds
    return True
```

### 7.4 Convergence Criteria

```python
def check_convergence(results_df):
    # Check mean time SE, not just win prob
    for strategy in strategies:
        times = results_df[results_df['strategy']==strategy]['total_time']
        se = times.std() / sqrt(len(times))
        if se > 0.5:  # Target: 0.5s precision on mean
            return False
    return True
```

---

## PHASE 8 REPAIR: BACKTEST & SENSITIVITY

### 8.1 Proper Backtest Protocol

1. **Replay Mode:** Use actual SC/VSC, actual weather, actual safety car periods
2. **Strategy Matching:** Exact match on (first_compound, stop_laps, compounds)
3. **Metrics:** Rank of actual strategy, probability actual was optimal
4. **Counterfactual:** What if team chose different strategy?

### 8.2 Sensitivity Analysis Protocol

**Pre-registered parameters:**
| Parameter | Base | Range | Steps |
|-----------|------|-------|-------|
| fuel_effect | 0.035 | [0.025, 0.045] | 3 |
| track_evo_effect | 0.015 | [0.005, 0.025] | 3 |
| pit_loss | circuit_median | [0.8×, 1.2×] | 3 |
| degradation_mult | 1.0 | [0.8, 1.2] | 3 |
| sc_rate | base | [0.5×, 2.0×] | 3 |

**Output:** Tornado plot of mean time change per parameter

---

## IMPLEMENTATION SEQUENCE

### Week 1: Foundation Repair
- [ ] Backup original `tyre.db` → `tyre_backup.db`
- [ ] Drop all model tables
- [ ] Fix Phase 2: stint assignment, SC/VSC detection, sign correction, calibration
- [ ] Add validation asserts to all Phase 2 outputs

### Week 2: Phase 3 Rebuild
- [ ] Recreate `tyre_model_fits`, `baseline_models` with validation
- [ ] Verify all slopes > 0 and in physical range
- [ ] Run baseline comparisons, document results

### Week 3: Phase 4-5 Rebuild
- [ ] Fix mixed-effects (PyMC or correct statsmodels)
- [ ] Re-run walk-forward V1/V2/V3
- [ ] Rebuild survival with valid slopes + covariates

### Week 4: Phase 6-8 Rebuild
- [ ] Fix pit loss delta method
- [ ] Fix SC/VSC slowdown (use raw laps)
- [ ] Rebuild simulator with fixed params + first compound
- [ ] Re-run backtest with proper matching

### Week 5: Validation & Documentation
- [ ] Full pipeline re-run
- [ ] Permutation tests, calibration checks
- [ ] Update LIMITATIONS.md, PROJECT_ARCHITECTURE.md
- [ ] BEFORE_AFTER_EVALUATION.md

---

## VALIDATION GATES (Must Pass to Proceed)

| Gate | Criterion | Phase |
|------|-----------|-------|
| G1 | Zero NaN stint_number; stint_number dtype=Int64 | 2 |
| G2 | All degradation slopes > 0, < 0.10 s/lap | 3 |
| G3 | Model beats all 3 baselines on MAE | 3 |
| G4 | Mixed-effects converges; slopes positive | 4 |
| G5 | V1/V2/V3 MAE differences reported with CI | 4 |
| G6 | Survival slopes positive; economic life < 100 laps | 5 |
| G6 | Pit loss delta method works (non-NaN) | 6 |
| G7 | SC slowdown > 0; VSC slowdown measured independently | 6 |
| G8 | Simulator first compound respected; 2-compound rule enforced | 7 |
| G9 | Backtest rank reported with exact matching | 8 |
| G10 | Sensitivity tornado plot generated | 8 |

---

## RISK MITIGATION

| Risk | Likelihood | Impact | Mitigation |
|------|------------|--------|------------|
| Mixed-effects still fails | Medium | High | Fallback to PyMC Bayesian; document |
| Fuel/track calibration impossible | Low | High | Use literature priors with wide uncertainty |
| Survival still unidentifiable | Medium | Medium | Report as limitation; use fixed-threshold life |
| Simulator still slow | Medium | Low | Reduce strategies, use vectorization |
| 2026 data unavailable | High | Medium | Note limitation; use 2023-2025 only |

---

## SUCCESS CRITERIA

**Minimum Viable Repair:**
- [ ] All degradation slopes positive and physically plausible
- [ ] Model beats baselines on walk-forward MAE
- [ ] Permutation test destroys signal
- [ ] Prediction intervals calibrated (80% coverage ≈ 80%)
- [ ] Simulator produces different results for different first compounds
- [ ] Backtest shows actual strategies in top 25% of candidates

**Full Repair:**
- [ ] Mixed-effects model converges with sensible random effects
- [ ] Survival model with covariates converges
- [ ] Circuit-specific pit loss and SC/VSC rates
- [ ] Sensitivity analysis shows fuel/track as dominant uncertainties
- [ ] Complete documentation with LIMITATIONS.md updated