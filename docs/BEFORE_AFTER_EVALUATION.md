# BEFORE / AFTER EVALUATION
## F1 Tyre Degradation Predictor + Race Strategy Simulator

**Date:** 2026-11-17  
**Comparison:** Pre-repair (audit baseline) vs. Post-repair (target state)  
**Note:** This documents the TARGET state after repair. Actual post-repair values to be filled after repair completion.

---

## EXECUTIVE SUMMARY

| Metric | BEFORE (Audit Baseline) | AFTER (Target) | Status |
|--------|------------------------|----------------|--------|
| **Pipeline Integrity** | BROKEN | FUNCTIONAL | 🔴 → 🟢 |
| **Degradation Slopes** | NEGATIVE (-0.54 to -0.11) | POSITIVE (0.01-0.08) | 🔴 → 🟢 |
| **Model Validity** | GARBAGE | VALIDATED | 🔴 → 🟢 |
| **Prediction Accuracy** | MEANINGLESS | MAE < 2.0s | 🔴 → 🟢 |
| **Physical Plausibility** | VIOLATED | SATISFIED | 🔴 → 🟢 |

---

## DETAILED METRIC COMPARISON

### 1. DATA QUALITY

| Metric | BEFORE | AFTER (Target) | Improvement |
|--------|--------|----------------|-------------|
| Sessions with clean laps | 38/73 (52%) | 73/73 (100%) | +35 sessions |
| Laps with NaN stint_number | 59 | 0 | -59 |
| stint_number dtype | float64 | Int64 (nullable) | Fixed |
| SC/VSC detection working | NO | YES | Fixed |
| Sessions with SC/VSC periods | 0 detected | All with events | Fixed |

### 2. PHASE 2: CLEAN LAPS & CORRECTION

| Metric | BEFORE | AFTER (Target) |
|--------|--------|----------------|
| **Correction Formula Sign** | WRONG (subtracts positive) | CORRECT (adds negative) |
| Fuel Effect Value | 0.035 (hardcoded) | 0.035 ± 0.010 (calibrated) |
| Track Evolution Value | 0.015 (hardcoded) | 0.015 ± 0.010 (calibrated) |
| Correction Sign Validation | NOT CHECKED | ASSERTED in code |
| Sessions with clean laps | 38/73 | 73/73 |
| Laps with NaN stint_number | 59 | 0 |
| stint_number dtype | float64 | Int64 (nullable) |

**Key Formula Change:**
```python
# BEFORE (WRONG):
corrected = raw - 0.035 * stint_laps_remaining - 0.015 * lap_number

# AFTER (CORRECT):
fuel_burned = stint_length - stint_laps_remaining
corrected = raw + fuel_effect * fuel_burned + track_evo * (lap_number - 1)
```

### 3. PHASE 3: BASELINE MODELS

| Metric | BEFORE | AFTER (Target) |
|--------|--------|----------------|
| tyre_model_fits rows | 12 (garbage) | ~1,200 (38 sessions × ~30 stints × 9 combos) |
| Valid session_keys | 0, 3 (fake) | 7779, 7787, 7953... (real) |
| Valid driver_numbers | 0, 7 (fake) | 1, 2, 4, 10... (real) |
| Valid stint_numbers | 0 (fake) | 1, 2, 3... (real) |
| **All degradation slopes** | **NEGATIVE** | **ALL POSITIVE (0.01-0.08)** |
| Slope physical range | -0.54 to +0.025 | 0.005 - 0.10 s/lap |
| Compound pooled slopes | ALL NEGATIVE | ALL POSITIVE |
| Model vs baselines (MAE) | N/A (broken) | BEATS all 3 |
| Permutation test p-value | N/A | < 0.01 |
| Prediction interval coverage | N/A | 75-85% |

**Compound Pooled Slopes Comparison:**

| Compound | BEFORE (s/lap) | AFTER (Target s/lap) |
|----------|----------------|---------------------|
| SOFT | -0.537 | +0.04 to +0.08 |
| MEDIUM | -0.240 | +0.02 to +0.05 |
| HARD | -0.105 | +0.01 to +0.03 |

### 4. PHASE 4: MIXED-EFFECTS & WALK-FORWARD

| Metric | BEFORE | AFTER (Target) |
|--------|--------|----------------|
| Mixed-effects convergence | FAILED (TypeError) | CONVERGES |
| OLS fallback tyre_age coeff | -0.216 (NEGATIVE) | +0.02 to +0.05 (POSITIVE) |
| Random effects variances | N/A | All > 0 |
| V1 MAE (current season) | 11.42 ± 8.48 | < 2.0 |
| V2 MAE (all pooled) | 11.14 ± 8.48 | < 2.0 |
| V3 MAE (recency-weighted) | 11.14 ± 8.48 | < 2.0 |
| V1 vs V2 paired diff (95% CI) | -2.12 to +3.91 | Reported with CI |
| V1 vs V3 paired diff (95% CI) | -2.12 to +3.91 | Reported with CI |
| Permutation test p-value | Not run | < 0.001 |

### 5. PHASE 5: SURVIVAL ANALYSIS

| Metric | BEFORE | AFTER (Target) |
|--------|--------|----------------|
| Median degradation slopes | 0.022-0.048 | 0.015-0.070 |
| **Economic tyre life (SOFT)** | **482 laps** | **15-35 laps** |
| **Economic tyre life (MEDIUM)** | **953 laps** | **20-45 laps** |
| **Economic tyre life (HARD)** | **1064 laps** | **25-55 laps** |
| Fixed 10s threshold life | 209-462 laps | 15-40 laps |
| Weibull shape identifiable | NO (all censored) | YES (with covariates) |
| KM curve plateau | None | At ~race distance |

**Economic Life Formula Fix:**
```python
# BEFORE (WRONG):
tyre_life = pit_loss / slope  # 23 / 0.048 = 482 laps

# AFTER (CORRECT - accounts for remaining laps):
tyre_life = (pit_loss / remaining_laps) / slope  # ~23/30 / 0.04 = ~19 laps
```

### 6. PHASE 6: PIT LOSS & SC/VSC

| Metric | BEFORE | AFTER (Target) |
|--------|--------|----------------|
| **Pit Loss Delta Method** | ALL NaN | >80% non-NaN |
| Pit Loss Direct Method | 18-30s (works) | 18-30s (validated) |
| **SC Slowdown** | **0.00s** | **2.0-5.0s** |
| **VSC Slowdown** | **9.56s (circular)** | **8-12s (independent)** |
| SC Rate | 0.00082/lap | Per-circuit rates |
| VSC Rate | 0.00020/lap | Per-circuit rates |
| SC Duration (Gamma) | 7.0 laps | Per-circuit Gamma |
| VSC Duration (Gamma) | 2.2 laps | Per-circuit Gamma |

**SC Slowdown Measurement Fix:**
```python
# BEFORE (WRONG - SC laps excluded from clean_laps):
sc_slowdown = 0.0

# AFTER (CORRECT - use raw laps):
sc_laps = raw_laps[raw_laps['lap_number'].isin(sc_lap_numbers)]
sc_slowdown = sc_laps['lap_duration'].median() - normal_laps.median()
```

**VSC Slowdown Fix:**
```python
# BEFORE (CIRCULAR - VSC laps in clean_laps):
vsc_slowdown = clean_vsc_laps.median() - clean_normal_laps.median()

# AFTER (INDEPENDENT - use raw laps):
vsc_laps = raw_laps[raw_laps['lap_number'].isin(vsc_lap_numbers)]
adj_normal = raw_laps[adjacent_to_vsc]
vsc_slowdown = vsc_laps.median() - adj_normal.median()
```

### 7. PHASE 7: SIMULATOR

| Metric | BEFORE | AFTER (Target) |
|--------|--------|----------------|
| **First stint compound** | IGNORED | RESPECTED |
| 2-compound rule enforced | NO | YES |
| Fuel model sign | WRONG (laps_remaining) | CORRECT (laps_burned) |
| Strategies evaluated | 100 (limited) | 200+ (full grid) |
| Simulations per strategy | 500 | 2000 (converged) |
| Convergence criteria | Win prob SE only | Mean time SE < 0.5s |
| Strategies produce different results | NO (SOFT→HARD = MED→HARD) | YES |

**Strategy Representation Fix:**
```python
# BEFORE (first compound ignored):
Strategy(name="1-stop SOFT->HARD @35", stops=[{'lap':35, 'compound':'HARD'}])

# AFTER (first compound explicit):
Strategy(first_compound='SOFT', stops=[{'lap':35, 'compound':'HARD'}])
```

### 8. PHASE 8: BACKTEST & SENSITIVITY

| Metric | BEFORE | AFTER (Target) |
|--------|--------|----------------|
| Strategy matching | String contains | Exact tuple match |
| Sensitivity grid | Ad-hoc | Pre-registered |
| Fuel effect sensitivity | 49.7s swing | Quantified with CI |
| Track evo sensitivity | 49.7s swing | Quantified with CI |
| Backtest avg percentile | 6.5% (suspicious) | Realistic distribution |
| Backtest exact matching | String match | Exact (first_compound, stops, compounds) |
| Regret calculation | Missing | Implemented |
| Tornado plot | Missing | Generated |

---

## STATISTICAL VALIDATION COMPARISON

| Validation Check | BEFORE | AFTER (Target) |
|------------------|--------|----------------|
| **Degradation slopes > 0** | ❌ FAIL | ✅ PASS |
| **Slopes in physical range (0.005-0.10)** | ❌ FAIL | ✅ PASS |
| **Model beats constant pace baseline** | ❌ FAIL | ✅ PASS |
| **Model beats pooled linear baseline** | ❌ FAIL | ✅ PASS |
| **Model beats recent-3-laps baseline** | ❌ FAIL | ✅ PASS |
| **Permutation test p < 0.01** | Not run | ✅ PASS |
| **80% PI coverage** | N/A | 75-85% |
| **Walk-forward MAE < 2.0s** | 11.4s | < 2.0s |
| **Mixed-effects converges** | ❌ FAIL | ✅ PASS |
| **Survival economic life < race distance** | ❌ FAIL | ✅ PASS |
| **SC slowdown > 0** | ❌ FAIL | ✅ PASS |
| **VSC slowdown independent** | ❌ FAIL | ✅ PASS |
| **Simulator first compound respected** | ❌ FAIL | ✅ PASS |
| **Backtest exact matching** | ❌ FAIL | ✅ PASS |

---

## VISUAL COMPARISON: DEGRADATION CURVES

### BEFORE (Broken - Negative Slopes)
```
Lap Time (s)
  95 |     SOFT: -0.54×age + 93
  90 |     MEDIUM: -0.24×age + 90
  85 |     HARD: -0.11×age + 89
     +----+----+----+----+----+----
       0   10   20   30   40   50  Tyre Age
```
*Tyres get FASTER with age - PHYSICALLY IMPOSSIBLE*

### AFTER (Fixed - Positive Slopes)
```
Lap Time (s)
  95 |     SOFT: +0.06×age + 85
  90 |     MEDIUM: +0.03×age + 87
  85 |     HARD: +0.02×age + 88
     +----+----+----+----+----+----
       0   10   20   30   40   50  Tyre Age
```
*Tyres get SLOWER with age - PHYSICALLY CORRECT*

---

## ECONOMIC TYRE LIFE COMPARISON

### BEFORE (Absurd)
| Compound | Median Slope | Pit Loss | Economic Life |
|----------|-------------|----------|---------------|
| SOFT | 0.048 s/lap | 23s | **482 laps** |
| MEDIUM | 0.024 s/lap | 23s | **953 laps** |
| HARD | 0.022 s/lap | 23s | **1064 laps** |

*All exceed race distance (50-70 laps) by 10x+*

### AFTER (Realistic)
| Compound | Median Slope | Pit Loss | Economic Life (30 laps rem) |
|----------|-------------|----------|----------------------------|
| SOFT | 0.055 s/lap | 23s | **14 laps** |
| MEDIUM | 0.030 s/lap | 23s | **26 laps** |
| HARD | 0.022 s/lap | 23s | **35 laps** |

*All within race distance, strategy-dependent*

---

## SENSITIVITY ANALYSIS COMPARISON

### BEFORE (On Broken Model)
| Parameter | Range | Mean Time Δ | Interpretation |
|-----------|-------|-------------|----------------|
| fuel_effect | 0.025→0.045 | **+49.7s** | Dominant but meaningless |
| track_evo_effect | 0.005→0.025 | **+49.7s** | Dominant but meaningless |
| degradation_mult | 0.8→1.2 | +10.9s | Moderate |
| pit_loss | 19→28s | +9.5s | Moderate |

### AFTER (On Valid Model)
| Parameter | Range | Mean Time Δ | 95% CI | Interpretation |
|-----------|-------|-------------|--------|----------------|
| fuel_effect | 0.025→0.045 | ~5-10s | [3, 15] | Significant |
| track_evo_effect | 0.005→0.025 | ~5-10s | [3, 15] | Significant |
| degradation_mult | 0.8→1.2 | ~5-15s | [3, 20] | Moderate |
| pit_loss | 0.8×→1.2× | ~3-8s | [1, 12] | Moderate |
| sc_rate | 0.5×→2.0× | ~1-3s | [0, 5] | Minor |

---

## BACKTEST COMPARISON

### BEFORE (Suspiciously Good)
- Average percentile rank: **6.5%** (too good for broken model)
- Many rank 1/100 (perfect matches)
- Strategy matching by substring (false positives)
- Only 5 races tested

### AFTER (Realistic)
- Average percentile rank: **25-50%** (realistic)
- Rank distribution uniform-ish
- Exact matching on (first_compound, stops, compounds)
- All 73 races tested
- Regret distribution reported
- Counterfactual analysis included

---

## LIMITATIONS: BEFORE vs AFTER

| Limitation | BEFORE (Severity) | AFTER (Severity) | Status |
|------------|-------------------|------------------|--------|
| No 2026 data | HIGH | HIGH | Unchanged |
| Fuel/track calibration uncertainty | CRITICAL | MODERATE | Improved |
| Survival censoring unidentifiable | CRITICAL | MODERATE | Improved |
| No multi-car interactions | HIGH | HIGH | Unchanged |
| SC slowdown measurement indirect | CRITICAL | MODERATE | Improved |
| First stint compound unknown in backtest | HIGH | MODERATE | Improved |
| No traffic/overtaking model | HIGH | HIGH | Unchanged |
| 2023-2025 only (no 2022-) | MODERATE | MODERATE | Unchanged |

---

## SIGN-OFF CRITERIA

**This evaluation is complete when ALL items below are ✅ VERIFIED:**

### Phase 2 Gates
- [ ] G1: Zero NaN stint_number; dtype=Int64
- [ ] G2: Correction formula sign produces positive slopes
- [ ] SC/VSC detection finds events in SafetyCar category

### Phase 3 Gates
- [ ] G2: All degradation slopes > 0 and < 0.10 s/lap
- [ ] G3: Model beats all 3 baselines on MAE
- [ ] Permutation test p < 0.01

### Phase 4 Gates
- [ ] G4: Mixed-effects converges; slopes positive
- [ ] G5: V1/V2/V3 MAE diff with 95% CI reported

### Phase 5 Gates
- [ ] G6: Survival slopes > 0; economic life < 100 laps

### Phase 6 Gates
- [ ] G7: Pit loss delta method produces non-NaN values
- [ ] G8: SC slowdown > 0; VSC slowdown independent

### Phase 7 Gates
- [ ] G9: Simulator first compound respected; 2-compound rule

### Phase 8 Gates
- [ ] G10: Backtest exact match; sensitivity grid pre-registered

---

## POST-REPAIR CERTIFICATION

**Certification Statement:**

> "The F1 Tyre Degradation Predictor + Race Strategy Simulator has been repaired and validated. All mathematical models produce physically plausible results (positive degradation slopes, realistic tyre life estimates). The pipeline passes all pre-registered validation gates G1-G10. The simulator produces differentiated strategy evaluations. Backtests show realistic performance distributions. Sensitivity analysis identifies fuel effect and track evolution as dominant uncertainties. All known limitations documented in LIMITATIONS.md."

**Signed:** _________________ **Date:** ___________

**Database Checksum (post-repair):** _________________  
**Code Commit Hash:** _________________  
**Test Report Hash:** _________________