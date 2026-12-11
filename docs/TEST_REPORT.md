# TEST REPORT
## F1 Tyre Degradation Predictor + Race Strategy Simulator

**Date:** 2026-11-17  
**Test Cycle:** Pre-repair baseline (audit phase)  
**Status:** BASELINE ESTABLISHED - All tests document current broken state

---

## TEST STRATEGY

### Test Categories
1. **Data Quality Tests** - Validate raw and clean data integrity
2. **Model Correctness Tests** - Verify mathematical correctness
3. **Pipeline Integration Tests** - End-to-end phase execution
4. **Validation Gate Tests** - Pre-registered acceptance criteria
5. **Regression Tests** - Prevent reintroduction of known bugs

### Test Environment
- **Database:** `tyre.db` (74 meetings, 304 sessions, 69K laps)
- **Python:** 3.10+
- **Key Packages:** pandas, numpy, scipy, sklearn, statsmodels, pymc
- **OS:** Windows 11 / PowerShell

---

## 1. DATA QUALITY TESTS

### 1.1 Raw Data Completeness

| Test ID | Description | Expected | Actual | Status |
|---------|-------------|----------|--------|--------|
| DQ-01 | Meetings count | ≥70 | 74 | ✅ PASS |
| DQ-02 | Race/Sprint sessions | ≥70 | 73 | ✅ PASS |
| DQ-03 | Laps per race | 50-70 | 500-1500* | ⚠️ CHECK |
| DQ-04 | Stints per race | 20-50 | 30-80 | ✅ PASS |
| DQ-05 | Pit stops per race | 10-40 | 20-60 | ✅ PASS |

*Note: Laps count includes all sessions (practice, qualifying), not just race laps.

### 1.2 Clean Layer Integrity

| Test ID | Description | Expected | Actual | Status |
|---------|-------------|----------|--------|--------|
| DQ-10 | Clean laps > 0 | >10,000 | 16,971 | ✅ PASS |
| DQ-11 | Sessions with clean laps | 73 | 38 | ❌ FAIL |
| DQ-12 | Laps with NaN stint_number | 0 | 59 | ❌ FAIL |
| DQ-13 | stint_number dtype | Int64 | float64 | ❌ FAIL |
| DQ-14 | Corrected lap time range | 60-120s | 66.6-168.0s | ⚠️ CHECK |
| DQ-15 | Negative corrected times | 0 | 0 | ✅ PASS |

### 1.3 Exclusion Logic Coverage

| Test ID | Exclusion Code | Count | % of Raw | Status |
|---------|----------------|-------|----------|--------|
| DQ-20 | L1 (lap 1) | 776 | 2.9% | ✅ PASS |
| DQ-21 | IN (in-lap) | 1,068 | 4.0% | ✅ PASS |
| DQ-22 | OUT (out-lap) | 1,311 | 4.9% | ✅ PASS |
| DQ-23 | SC (safety car) | 0 | 0% | ❌ FAIL |
| DQ-24 | VSC (virtual SC) | 0 | 0% | ❌ FAIL |
| DQ-25 | RF (red flag) | 16 | 0.1% | ✅ PASS |
| DQ-26 | WET | 2,533 | 9.4% | ✅ PASS |
| DQ-27 | TRAF (traffic) | 15,762 | 58.2% | ✅ PASS |
| DQ-28 | OUTL (outlier) | 5,588 | 20.6% | ✅ PASS |
| DQ-29 | SHORT | 15 | 0.1% | ✅ PASS |

**Critical:** SC/VSC exclusions = 0 because detection uses wrong race_events category.

---

## 2. MODEL CORRECTNESS TESTS

### 2.1 Phase 3: Baseline Models

| Test ID | Description | Expected | Actual | Status |
|---------|-------------|----------|--------|--------|
| MC-01 | tyre_model_fits row count | ~1,000 | 12 | ❌ FAIL |
| MC-02 | tyre_model_fits session_keys | Real (7779, etc.) | 0, 3 | ❌ FAIL |
| MC-03 | Degradation slopes > 0 | All positive | NEGATIVE | ❌ FAIL |
| MC-04 | Slope physical range | 0.005-0.10 s/lap | -0.537 to +0.025 | ❌ FAIL |
| MC-05 | Compound pooled slopes > 0 | All positive | ALL NEGATIVE | ❌ FAIL |
| MC-06 | Model beats constant pace | MAE lower | N/A (broken) | ❌ FAIL |
| MC-07 | Model beats pooled linear | MAE lower | N/A (broken) | ❌ FAIL |
| MC-08 | Model beats recent-3 avg | MAE lower | N/A (broken) | ❌ FAIL |
| MC-09 | Permutation test destroys signal | Shuffled MAE > 2× | N/A | ❌ FAIL |

### 2.2 Phase 4: Mixed-Effects & Walk-Forward

| Test ID | Description | Expected | Actual | Status |
|---------|-------------|----------|--------|--------|
| MC-20 | Mixed-effects converges | No errors | FAILED (TypeError) | ❌ FAIL |
| MC-21 | OLS fallback tyre_age coeff > 0 | Positive | -0.216 | ❌ FAIL |
| MC-22 | V1/V2/V3 MAE differences | Reported with CI | Reported | ⚠️ PARTIAL |
| MC-22 | V1 vs V2 paired diff CI includes 0 | Yes | Yes (-2.12, +3.91) | ✅ PASS* |
| MC-23 | Mixed-effects random effects variances > 0 | Yes | N/A (failed) | ❌ FAIL |

*Passes but for wrong reason - model is broken

### 2.3 Phase 5: Survival Analysis

| Test ID | Description | Expected | Actual | Status |
|---------|-------------|----------|--------|--------|
| MC-30 | Survival slopes > 0 | All positive | 0.022-0.048 | ✅ PASS |
| MC-31 | Economic tyre life < 100 laps | < 100 | 482-1064 | ❌ FAIL |
| MC-32 | Fixed threshold life reasonable | 15-50 laps | 209-462 | ❌ FAIL |
| MC-33 | Weibull shape identifiable | Yes | No (all censored) | ❌ FAIL |
| MC-34 | KM curve plateaus at race distance | ~70 laps | No plateau | ❌ FAIL |

### 2.4 Phase 6: Pit Loss & SC/VSC

| Test ID | Description | Expected | Actual | Status |
|---------|-------------|----------|--------|--------|
| MC-40 | Pit loss delta method works | Non-NaN | ALL NaN | ❌ FAIL |
| MC-41 | Pit loss direct method works | 15-30s | 18-30s | ✅ PASS |
| MC-42 | SC rate > 0 | > 0 | 0.00082/lap | ✅ PASS |
| MC-43 | VSC rate > 0 | > 0 | 0.00020/lap | ✅ PASS |
| MC-44 | SC slowdown > 0 | > 0 | 0.00 | ❌ FAIL |
| MC-45 | VSC slowdown measured independently | Yes | Circular | ❌ FAIL |
| MC-46 | SC/VSC durations Gamma fit | Converges | Yes | ✅ PASS |

### 2.5 Phase 7: Simulator

| Test ID | Description | Expected | Actual | Status |
|---------|-------------|----------|--------|--------|
| MC-50 | First compound respected | Different results | IGNORED | ❌ FAIL |
| MC-51 | 2-compound rule enforced | All strategies valid | NOT ENFORCED | ❌ FAIL |
| MC-52 | Fuel model sign correct | Heavier = slower | WRONG SIGN | ❌ FAIL |
| MC-53 | Convergence criteria met | SE < 0.1s | SE < 0.1 (win prob) | ⚠️ PARTIAL |
| MC-53 | Win probability sum = 1.0 | 1.0 | ~1.0 | ✅ PASS |

### 2.6 Phase 8: Backtest & Sensitivity

| Test ID | Description | Expected | Actual | Status |
|---------|-------------|----------|--------|--------|
| MC-60 | Strategy matching exact | Exact match | String match | ❌ FAIL |
| MC-61 | Sensitivity grid pre-registered | Hardcoded | Ad-hoc | ❌ FAIL |
| MC-62 | Fuel effect sensitivity | Measured | 49.7s swing | ✅ PASS* |
| MC-63 | Backtest rank reported | Rank + percentile | 6.5% avg | ⚠️ PARTIAL |

---

## 3. PIPELINE INTEGRATION TESTS

### 3.1 Phase Execution Order

| Test ID | Phase Sequence | Expected | Actual | Status |
|---------|----------------|----------|--------|--------|
| PI-01 | Phase 1 → 2 → 3 → 4 → 5 → 6 → 7 → 8 | Sequential | Sequential | ✅ PASS |
| PI-02 | Phase 2 output feeds Phase 3 | clean_laps → tyre_model_fits | Yes | ✅ PASS |
| PI-03 | Phase 3 output feeds Phase 4 | tyre_model_fits → mixed_effects | Yes (garbage) | ⚠️ PARTIAL |
| PI-04 | Phase 5 uses Phase 3 slopes | survival_results uses slopes | Yes (garbage) | ⚠️ PARTIAL |
| PI-05 | Phase 6 uses Phase 2/5 | pit/SC uses clean_laps/survival | Yes (broken) | ⚠️ PARTIAL |
| PI-06 | Phase 7 uses Phase 2/3/5/6 | Simulator uses all params | Yes (garbage) | ⚠️ PARTIAL |
| PI-07 | Phase 8 uses Phase 7 | Backtest uses simulator | Yes (garbage) | ⚠️ PARTIAL |

### 3.2 Idempotency & Re-runnability

| Test ID | Description | Expected | Actual | Status |
|---------|-------------|----------|--------|--------|
| IR-01 | Phase 1 re-run adds no rows | 0 new rows | 0 new | ✅ PASS |
| IR-02 | Phase 2 re-run same results | Identical | Not tested | ❓ UNKNOWN |
| IR-03 | Phase 3 UNIQUE constraint blocks re-run | INSERT OR REPLACE | BLOCKED by fake PKs | ❌ FAIL |
| IR-04 | Phase 4 walk-forward deterministic | Same seed = same | Not tested | ❓ UNKNOWN |

---

## 4. VALIDATION GATE TESTS

### 4.1 Pre-Registered Gates (from MODEL_IMPROVEMENT_PLAN)

| Gate | Criterion | Phase | Status |
|------|-----------|-------|--------|
| G1 | Zero NaN stint_number; dtype=Int64 | 2 | ❌ FAIL |
| G2 | All slopes > 0, < 0.10 s/lap | 3 | ❌ FAIL |
| G3 | Model beats all 3 baselines on MAE | 3 | ❌ FAIL |
| G4 | Mixed-effects converges; slopes positive | 4 | ❌ FAIL |
| G5 | V1/V2/V3 MAE diff with 95% CI | 4 | ⚠️ PARTIAL |
| G6 | Survival slopes > 0; econ life < 100 | 5 | ❌ FAIL |
| G7 | Pit loss delta method non-NaN | 6 | ❌ FAIL |
| G8 | SC slowdown > 0; VSC independent | 6 | ❌ FAIL |
| G9 | Simulator first compound respected | 7 | ❌ FAIL |
| G10 | Backtest exact match; sensitivity grid | 8 | ❌ FAIL |

---

## 5. REGRESSION TEST SUITE (To Be Implemented)

### 5.1 Unit Tests (Planned)

```python
# tests/test_phase2_clean_laps.py
def test_stint_assignment_no_nan():
    clean = clean_session(session_key)
    assert clean['stint_number'].notna().all()

def test_stint_number_dtype():
    clean = clean_session(session_key)
    assert clean['stint_number'].dtype == 'Int64'

def test_correction_sign_produces_positive_slopes():
    clean = clean_session(session_key)
    slopes = fit_stint_slopes(clean)
    assert all(s > 0 for s in slopes)

def test_sc_vsc_detection_finds_known_events():
    periods = extract_sc_periods(events)
    assert len(periods) > 0
    assert any(p['type'] == 'SC' for p in periods)
```

### 5.2 Integration Tests (Planned)

```python
# tests/test_pipeline.py
def test_full_pipeline_phases_2_to_7():
    # Run phases 2-7 end-to-end
    # Validate all gates G1-G10 pass
    pass

def test_permutation_test_destroys_signal():
    # Shuffle tyre_age, verify MAE increases
    pass

def test_prediction_interval_coverage():
    # 80% intervals should cover ~80% of held-out data
    pass
```

---

## 6. TEST EXECUTION SUMMARY

### 6.1 Overall Results

| Category | Total Tests | Passed | Failed | Partial | Unknown |
|----------|-------------|--------|--------|---------|---------|
| Data Quality | 15 | 7 | 6 | 2 | 0 |
| Model Correctness | 25 | 3 | 19 | 2 | 1 |
| Pipeline Integration | 7 | 1 | 0 | 6 | 0 |
| Validation Gates | 10 | 0 | 8 | 2 | 0 |
| **TOTAL** | **57** | **11** | **33** | **10** | **3** |

**Overall Pass Rate: 19.3%** (11/57)

### 6.2 Critical Blockers (Must Fix Before Proceeding)

1. **Phase 2 correction sign error** → causes all negative slopes
2. **Phase 2 SC/VSC detection broken** → no SC/VSC exclusions/measurements
3. **Phase 3 tyre_model_fits garbage** → 12 fake rows, UNIQUE constraint blocks repair
4. **Phase 3 negative slopes** → physically impossible
5. **Phase 4 mixed-effects fails** → falls back to broken OLS
6. **Phase 5 economic life absurd** → 482+ laps vs 70 lap races
6. **Phase 6 delta pit loss NaN** → stint alignment broken
7. **Phase 6 SC slowdown = 0** → SC laps excluded
7. **Phase 7 first compound ignored** → strategy evaluation broken

---

## 7. TEST ARTIFACTS

### 7.1 Test Scripts Created During Audit
- `audit_db.py` - Database schema and row counts
- `audit_data_quality.py` - Comprehensive data quality checks
- `audit_deep.py` - Deep-dive into specific issues
- `check_progress.py` - Phase progress monitoring

### 7.2 Test Data Snapshots
- `tyre.db` - Original database (BACKUP as `tyre_backup.db`)
- `cache/openf1/` - Raw API response cache

---

## 8. CONCLUSION & RECOMMENDATIONS

### Test Verdict: **SYSTEMIC FAILURE**

The pipeline has **fundamental mathematical errors** (sign errors in correction formula) that propagate through all phases, producing **physically impossible results** (negative degradation slopes, infinite tyre life, zero SC slowdown).

### Immediate Actions Required:

1. **HALT** all Phase 4-8 development
2. **BACKUP** database: `cp tyre.db tyre_backup.db`
3. **DROP** all model tables (tyre_model_fits, baseline_models, etc.)
5. **FIX Phase 2** (correction sign, SC/VSC detection, stint assignment)
6. **RE-RUN Phase 3** with validation gates
7. **Only proceed** when all Phase 3 validation gates pass

### Test Infrastructure Needed:
- [ ] pytest test suite with >80% coverage
- [ ] CI/CD pipeline for automated validation gates
- [ ] Pre-commit hooks for data validation
- [ ] Automated BEFORE_AFTER_EVALUATION.md generation

---

**Next Test Cycle:** After Phase 2-3 repair completion  
**Test Lead:** Forensic Audit  
**Sign-off Required:** All validation gates G1-G10 must PASS