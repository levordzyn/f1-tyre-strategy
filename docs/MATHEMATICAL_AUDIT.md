# MATHEMATICAL AUDIT REPORT
## F1 Tyre Degradation Predictor + Race Strategy Simulator

**Date:** 2026-11-17  
**Scope:** All mathematical models, statistical methods, and computational implementations  
**Standard:** Scientific correctness, physical plausibility, statistical rigor

---

## 1. DEGRADATION MODEL SPECIFICATION

### 1.1 Intended Model (Phase 0 Pre-Registration)
```
corrected_lap_time = base_pace + degradation(tyre_age, compound) 
                     + fuel_effect × fuel_laps_remaining 
                     + track_evo_effect × lap_number 
                     + ε
```
Where:
- `degradation(tyre_age, compound) = slope_compound × tyre_age` (linear)
- `fuel_effect` ∈ [0.025, 0.035, 0.045] s/lap (sensitivity grid)
- `track_evo_effect` ∈ [0.005, 0.015, 0.025] s/lap (sensitivity grid)
- `ε` ~ N(0, σ²) with σ ≈ 0.3 s/lap

### 1.2 Actual Implementation (Phase 2: clean_laps.py)

```python
def compute_corrected_lap_time(row, fuel_effect, track_evo_effect, 
                                stint_laps_remaining, race_lap_number):
    raw = row['lap_duration']
    return raw - fuel_effect * stint_laps_remaining - track_evo_effect * race_lap_number
```

**Issues:**
1. **HARDCODED PARAMETERS:** `fuel_effect=0.035`, `track_evo_effect=0.015` are not estimated from data
2. **WRONG FUEL MODEL:** Uses `stint_laps_remaining` (laps left in stint) not `race_laps_remaining` (fuel mass decreases over whole race)
3. **LINEAR TRACK EVOLUTION:** Assumes constant improvement per lap, but track evolution is non-linear (fast early, asymptotic)
4. **NO INTERACTION:** Fuel and track effects assumed additive, but may interact

---

## 2. DEGRADATION SLOPE ESTIMATION

### 2.1 Phase 3: Per-Stint Robust Linear Fit (tyre_model_baseline.py)

```python
def robust_fit(x, y):
    huber = HuberRegressor(epsilon=1.35, max_iter=1000, alpha=0.0001)
    huber.fit(X, y)
    slope = huber.coef_[0]
    # Approximate SE using residual MAD
    scale = 1.4826 * np.median(np.abs(residuals - np.median(residuals)))
    slope_se = scale / np.sqrt(x_var)
```

**Issues:**
1. **Huber with α=0.0001** - Ridge penalty biases slope toward zero
2. **SE approximation** uses MAD of residuals, not proper bootstrap/Huber covariance
3. **Minimum 5 laps** per stint - too few for robust estimation
4. **No weighting** by stint length or data quality

### 2.2 Actual Results: NEGATIVE SLOPES (PHYSICALLY IMPOSSIBLE)

| Model | Compound | Slope (s/lap) | SE | R² |
|-------|----------|---------------|-----|-----|
| Compound Pooled (OLS) | HARD | **-0.105** | - | - |
| Compound Pooled (OLS) | MEDIUM | **-0.240** | - | - |
| Compound Pooled (OLS) | SOFT | **-0.537** | - | - |
| Per-Stint (Huber) | HARD | -0.049 to +0.025 | 0.004-0.012 | 0.20-0.75 |
| Per-Stint (Huber) | MEDIUM | -0.048 | 0.007 | 0.60 |

**Mathematical Proof of Overcorrection:**

The correction formula:
```
corrected = raw - 0.035 × stint_laps_remaining - 0.015 × lap_number
```

For a typical stint:
- Stint length: 20 laps
- Lap 1: correction = 0.035×20 + 0.015×1 = 0.715s
- Lap 20: correction = 0.035×1 + 0.015×20 = 0.335s
- **Correction DECREASES by 0.38s over stint**

But actual fuel burn effect: fuel mass decreases → car gets LIGHTER → lap time DECREASES (gets faster)
Track evolution: track gets faster → lap time DECREASES

So both corrections should be **negative** (subtracting a negative = adding time), but the formula subtracts positive values.

**Actual physics:**
- Fuel effect: ~0.03-0.04 s/lap per kg × ~1.5 kg/lap = **0.045-0.06 s/lap** (car gets faster)
- Track evolution: **0.01-0.03 s/lap** (track gets faster)
- **Net correction should be negative** (raw time already includes these improvements)

**The formula has the WRONG SIGN** - it subtracts positive values when it should add negative values (or subtract negative values).

---

## 3. CORRECTED LAP TIME FORMULA

### 3.1 Proper Physical Model

Let:
- `m_fuel(l)` = fuel mass at lap l (decreasing)
- `v_track(l)` = track speed factor at lap l (increasing)
- `m_car` = minimum car weight (798 kg)
- `k_fuel` = fuel sensitivity (s/kg/lap) ≈ 0.03-0.04 s/kg
- `k_track` = track evolution (s/lap) ≈ 0.01-0.03

Raw lap time:
```
raw_time(l) = base_pace + degradation(tyre_age) 
            - k_fuel × (m_fuel(l) - m_fuel(1))  # negative = faster
            - k_track × (l - 1)                 # negative = faster
            + ε
```

### 3.2 Corrected Time (Removing Fuel & Track)
```
corrected(l) = raw_time(l) 
             + k_fuel × (m_fuel(l) - m_fuel(1))  # add back fuel effect
             + k_track × (l - 1)                 # add back track effect
             = base_pace + degradation(tyre_age) + ε
```

**Key Insight:** We ADD the fuel/track effects back (they're negative in raw time).

Current code does:
```python
corrected = raw - 0.035 × fuel_laps_remaining - 0.015 × lap_number
```

This is equivalent to:
```
corrected = base + degradation - 0.035×fuel_rem - 0.015×lap + ε
```

But `fuel_rem` decreases with lap number, so `-0.035×fuel_rem` becomes LESS NEGATIVE over stint (i.e., adds time). This is the **opposite** of what fuel burn does.

**Correct approach:**
```python
# Fuel laps BURNED so far (increasing)
fuel_burned = stint_length - stint_laps_remaining
corrected = raw + 0.035 × fuel_burned + 0.015 × (lap_number - 1)
```

Or better: estimate `k_fuel` and `k_track` from data using stint-level fuel mass.

---

## 4. MIXED-EFFECTS MODEL (Phase 4)

### 4.1 Specification (Pre-Registered)
```
lap_time ~ compound × tyre_age + fuel + track_evo + (1|driver) + (1|stint) + (1|race)
```

### 4.2 Implementation Failure
```python
formula = 'corrected_lap_time_v2 ~ C(compound) * tyre_age + (1|driver_id) + (1|stint_id)'
model = smf.mixedlm(formula, df, groups=df['driver_id'])
```

**Failure:** "Error evaluating factor: TypeError: Cannot perform 'ror_' with a dtyped [object] array"
- statsmodels mixedlm cannot handle categorical × numeric interaction with random effects this way
- Fell back to OLS

### 4.3 OLS Fallback Results
```
corrected_lap_time_v2 ~ C(compound) * tyre_age

Intercept (MEDIUM, age=0): 89.62s
HARD vs MEDIUM: -0.52s
SOFT vs MEDIUM: +1.39s
tyre_age (MEDIUM): -0.216 s/lap    ← NEGATIVE!
HARD × tyre_age: +0.113 s/lap
SOFT × tyre_age: -0.214 s/lap
```

**Interpretation:** Medium tyres get 0.216s FASTER per lap of age - IMPOSSIBLE.

---

## 5. SURVIVAL ANALYSIS (Phase 5)

### 5.1 Economic Tyre Life Definition
```
tyre_life = pit_loss / degradation_slope
```
Where `degradation_slope` = marginal time loss per lap from tyre age.

**Problem:** With slope ≈ 0.02-0.05 s/lap and pit_loss ≈ 23s:
```
SOFT: 23 / 0.048 = 482 laps
MEDIUM: 23 / 0.024 = 958 laps
HARD: 23 / 0.022 = 1,045 laps
```
**These exceed race distance (50-70 laps) by 10x** - tyre life never reached.

### 5.2 Censoring Assumptions
- All stints are **right-censored** (team chooses to pit, not tyre failure)
- "Failure" = degradation exceeds economic threshold
- But we never observe failure → KM curve flat, Weibull shape unidentifiable

### 5.3 Weibull MLE Issues
```python
def neg_log_lik(params):
    shape, scale = params
    log_pdf = log(weibull_min.pdf(t, shape, scale))
    log_sf = log(weibull_min.sf(t, shape, scale))
    ll = sum((1-c) * log_pdf + c * log_sf)  # c=1 for censored
```
**Issues:**
1. All `c=1` (right-censored) → only survival function used, no PDF information
2. Shape parameter unidentifiable with only right-censored data
3. Scale estimate = median stint length (driven by strategy, not tyre physics)

---

## 6. PIT LOSS MODEL (Phase 6)

### 6.1 Delta Method (Failed)
```python
pit_loss = (in_lap_time + out_lap_time) - 2 × expected_normal_lap
```
**Failed because:** Stint boundaries don't align with pit stops → in/out laps not correctly identified

### 6.2 Direct Method (Used)
```python
pit_loss = median(pit_duration) per circuit
```
- Range: 18.2s (Melbourne) to 30.2s (Imola)
- Median: 23.7s
- **Issue:** `pit_duration` = total pit lane time, not stationary time
- `stop_duration` (stationary) only 549/2090 non-null, mean 3.7s

---

## 7. SC/VSC MODEL (Phase 6)

### 7.1 Event Rate Estimation
```
sc_rate = count(SC periods) / total_laps = 57 / 69,213 = 0.00082/lap
vsc_rate = 14 / 69,213 = 0.00020/lap
```

**Issues:**
1. Denominator = total laps in dataset, not laps at risk (excludes SC/VSC laps)
2. No circuit-specific rates (varies hugely by circuit)
3. No time-varying rate (SC more likely early/late race)

### 7.2 Duration Distribution (Gamma Fit)
```python
shape, loc, scale = gamma.fit(durations, floc=0)
```
**Issues:**
1. SC durations bimodal (short VSC-like SC vs long SC)
2. Gamma assumes unimodal
3. Small sample (57 SC, 14 VSC)

### 7.3 SC/VSC Slowdown (Circular)
```python
sc_slowdown = median(SC_lap_times) - median(normal_lap_times)
vsc_slowdown = median(VSC_lap_times) - median(normal_lap_times)
```
**Result:** SC slowdown = 0.0s (SC laps EXCLUDED from clean_laps!)
VSC slowdown = 9.56s (VSC laps INCLUDED but VSC laps are slower by definition)

**Circular Logic:** VSC laps are slow because delta-time enforced → we measure that slowness → use it to predict VSC slowness.

---

## 8. SIMULATOR MATHEMATICS (Phase 7)

### 8.1 Lap Time Model
```python
lap_time = base_pace + compound_degradation[compound] × tyre_age
         + fuel_effect × fuel_laps_remaining
         + track_evo_effect × lap_number
         + noise
```

**Issues:**
1. **First stint compound IGNORED** - `get_stint_plan()` uses `stops[0]['compound']` for first stint but strategy generation doesn't specify it
2. **Fuel model wrong:** Uses `fuel_laps_remaining` (decreasing) but fuel effect should be on `laps_burned` (increasing)
3. **No tyre age reset:** After pit stop, tyre_age resets to 1 but compound degradation continues from previous stint's compound
4. **No interaction:** Fuel × degradation, track × degradation ignored

### 8.2 Strategy Generation
```python
# 1-stop: pit_lap ∈ {20,25,30,35,40}, compounds ∈ {SOFT,MED,HARD}²
# 2-stop: pit1 ∈ {15,20,25}, pit2 ∈ {pit1+15, pit1+25, ...}
```
- Only 100 strategies evaluated (arbitrary limit)
- No optimization, just grid search
- No mandatory compound rule enforcement (2 compounds required but not enforced)

### 8.3 Monte Carlo Convergence
```python
def check_convergence(results_df, target_se=0.1):
    p = wins / n_sims
    se = sqrt(p * (1-p) / n_sims)
    return se < target_se
```
- Checks win probability SE, not mean time SE
- 500 sims sufficient for win prob but not for time distribution tails

---

## 9. BACKTEST METHODOLOGY (Phase 8)

### 9.1 Replay Mode
- Uses actual SC/VSC events from race
- Simulates all candidate strategies
- Ranks actual strategy among candidates

**Flaws:**
1. **Strategy matching by string:** `"SOFT" in strategy_name` - false matches
2. **First compound unknown:** Assumes MEDIUM for first stint
3. **No driver/team differences:** All cars identical
4. **No traffic/overtaking:** Single car in clean air

### 9.2 Sensitivity Analysis
```python
for param in [pit_loss, fuel_effect, track_evo, degradation_mult]:
    for val in [0.8×, 1.0×, 1.2×]:
        re-run simulation
```
**Results:** fuel_effect and track_evo each cause ~50s swing in 70-lap race
- **Confirms:** These parameters dominate uncertainty
- **But:** Analysis done on broken model → meaningless

---

## 10. SUMMARY OF MATHEMATICAL ERRORS

| # | Component | Error | Severity | Fix |
|---|-----------|-------|----------|-----|
| 1 | Fuel correction sign | Subtracts positive instead of adding negative | CRITICAL | Flip sign, use `laps_burned` |
| 2 | Track evolution sign | Same as fuel | CRITICAL | Flip sign |
| 3 | Fuel model variable | Uses `laps_remaining` not `laps_burned` | CRITICAL | Change variable |
| 4 | Huber penalty | α=0.0001 biases slope to zero | HIGH | Remove or tune α |
| 4 | Mixed-effects spec | statsmodels can't parse formula | HIGH | Use proper syntax or Bayesian |
| 5 | Survival censoring | All right-censored, no failures | HIGH | Acknowledge unidentifiable |
| 6 | SC slowdown | SC laps excluded → 0 | HIGH | Use raw laps for SC effect |
| 7 | VSC slowdown | Circular (VSC laps in clean_laps) | HIGH | Use separate measurement |
| 8 | First stint compound | Ignored in simulator | HIGH | Add to strategy definition |
| 9 | Delta pit loss | Stint boundaries wrong | MEDIUM | Fix stint assignment |
| 10 | SC/VSC detection | Wrong race_events category | MEDIUM | Use SafetyCar category |

---

## 11. CORRECTED MATHEMATICAL FRAMEWORK

### 11.1 Lap Time Generating Process
```
y_ijl = β_0 + β_compound[c] × a_ijl + β_fuel × f_ijl + β_track × l
        + u_driver[j] + u_stint[i] + u_race[l] + ε_ijl

where:
- y_ijl = raw lap time for driver j, stint i, lap l
- a_ijl = tyre age (1, 2, 3, ...)
- f_ijl = fuel mass at start of lap (decreasing)
- l = lap number in race (1, 2, ...)
- u ~ N(0, σ²_u) random effects
- ε ~ N(0, σ²_ε)
```

### 11.2 Identification Strategy
1. **Within-stint:** Fuel and track evolution nearly linear over short stint → estimate `β_compound` from curvature
2. **Between-stints:** Different compounds at same age → identify compound effects
3. **Across races:** Different circuits, conditions → identify `β_fuel`, `β_track`

### 11.3 Estimation Approach
1. **Stage 1:** Per-stint robust linear fit of raw_time ~ tyre_age + fuel_remaining + lap_number
2. **Stage 2:** Pool stint slopes with mixed-effects (compound × tyre_age fixed, random driver/stint/race)
3. **Stage 3:** Calibrate fuel/track from Stage 1 residuals using known fuel masses
4. **Stage 4:** Survival analysis with proper interval censoring (stint end = strategy choice)

---

## 12. VALIDATION REQUIREMENTS

Before any model can be trusted:

1. **Sign constraint:** `degradation_slope > 0` for all compounds (enforce via constrained optimization)
2. **Magnitude constraint:** `0.01 < slope < 0.10` s/lap (prior from physics)
3. **Cross-validation:** Walk-forward by race, not random split
4. **Calibration:** Prediction intervals must cover 80% of held-out laps
5. **Permutation test:** Shuffle tyre_age → MAE must increase significantly
6. **Baseline dominance:** Model must beat constant pace, pooled linear, recent-3-laps

---

## CONCLUSION

**Every mathematical component in the pipeline has at least one critical error.** The degradation model has the wrong sign for fuel/track corrections, producing negative slopes. The mixed-effects model failed to converge. Survival analysis uses unidentifiable parameters. The simulator ignores first-stint compound. The backtest uses a broken model.

**No result from this pipeline can be trusted.** A complete rebuild from Phase 2 upward is required, with proper sign conventions, estimated (not hardcoded) correction parameters, and validation at each step.