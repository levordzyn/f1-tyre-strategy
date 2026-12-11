# Phase 7 Remediation Changelog

## Summary
All P0 and P1 issues from the Phase 7 audit have been addressed. The simulator now correctly resolves circuit and lap-count configuration, generates valid strategies within race distance, implements proper paired statistics with CRN, and reports convergence accurately.

---

## Files Modified

### `simulator_v2.py` — Core Simulator

| Change | Function/Location | Before | After | Reason |
|--------|-------------------|--------|-------|--------|
| Added CLI argument parsing | `if __name__ == "__main__"` | Hardcoded defaults | `argparse` with `--circuit`, `--total_laps`, `--n_sims`, `--seed` | Fix P0-1: CLI args ignored |
| Fixed 2-stop pit stop bounds | `generate_candidate_strategies()` | `range(pit1+10, 56, 10)` | Dynamic: `min(max_pit2+1, total_laps-1)` | Fix P0-2: pit stops beyond race distance |
| Added strategy count limits | `generate_candidate_strategies()` | No limits | `max_2stop_per_combo=10`, `max_total_strategies=400` | Fix P0-3: strategy explosion |
| Corrected paired SE reporting | `main()` | "Simulations needed: 2" & "577" | Clear individual vs paired distinction | Fix P1-1 |
| Separated convergence reporting | `main()` | Single "Convergence: NO" | Separate individual & paired | Fix P1-1, P1-4 |
| Clarified paired SE message | `main()` | "Simulations needed: 1" | "max(1, sims_needed)" | Fix P1-1 confusion |
| Separated convergence checks | `main()` | Single check | Individual + Paired separate | Fix P1-4 |

### `stage5_survival_v6.py` — Survival Analysis

| Change | Location | Before | After | Reason |
|--------|----------|--------|-------|--------|
| Renamed "economic life" | Multiple | "economic life" | "economic replacement threshold" | Fix P1-3 terminology |
| Corrected bias direction | `fit_survival_models()` docstring | "biases upward" | "biases SMALLER" | Fix P1-3 math error |
| Renamed function | `economic_tyre_life()` | `economic_tyre_life()` | `economic_replacement_threshold()` | Terminology consistency |
| Renamed DataFrame column | `main()` | `economic_life` | `economic_replacement_threshold` | Terminology consistency |
| Updated print statements | `main()` | "Economic tyre life" | "Economic replacement threshold" | Terminology consistency |
| Added bias docstring | `fit_survival_models()` | No docstring | Explains da*/dβ < 0 | Fix P1-3 documentation |

### `PROJECT_ARCHITECTURE.md` — Architecture Documentation

| Change | Section | Before | After |
|--------|---------|--------|-------|
| MAE values | 6.4 Walk-Forward | ~11.4s / ~11.1s | 8.26s / 8.72s |
| Survival terminology | 6.5 Survival | "Economic life" | "Economic replacement threshold" |
| Bias direction | Limitations | "biases upward" | "biases SMALLER" |
| Convergence numbers | 6.7 | "3000 sims" | "~5,800 (individual) / ~578 (paired)" |
| Track evolution sign | Root Cause | "sign error" | "both correct for purpose" |
| Fuel model | Root Cause | "inconsistent" | "both race-relative" |

### `LIMITATIONS.md` — Limitations Document

| Change | Item | Before | After |
|--------|------|--------|-------|
| Bias direction | Phase 5, #5.1 | "biases upward" | "biases SMALLER" |
| Fixed issues | New section F1-F21 | — | 21 items documented |
| Severity summary | New table | — | 8 High, 15 Medium, 6 Low |
| Convergence target | Phase 7, #7.1 | "3000 sims" | "~5,800 (individual) / ~578 (paired)" |

### `REPAIR_CHANGELOG.md` — Repair Log

| Entry | Phase | Description |
|-------|-------|-------------|
| F1 | 2 | Track evolution sign claim corrected (both signs correct) |
| F2 | 2/7 | Fuel model consistency verified (both race-relative) |
| F3 | 5 | Selection bias direction corrected (SMALLER not larger) |
| F4 | 7 | Paired comparison implemented (CRN, paired SE=0.022s) |
| F5 | 7 | Convergence target corrected (5,800 individual / 578 paired) |
| F6 | 7 | Strategy count cap added (400 max) |
| F7 | 7 | 2-stop pit bounds dynamic (respect total_laps) |
| F8 | 5 | Terminology: "economic replacement threshold" |
| F9 | 7 | Convergence reporting separated (individual vs paired) |

---

## Files Created (Audit Output)

| File | Purpose |
|------|---------|
| `AUDIT_PHASE7_REMEDIATION/01_EXECUTIVE_SUMMARY.md` | High-level summary |
| `AUDIT_PHASE7_REMEDIATION/02_ROOT_CAUSE_ANALYSIS.md` | Detailed root causes |
| `AUDIT_PHASE7_REMEDIATION/03_CONFIGURATION_AND_CIRCUIT_AUDIT.md` | CLI, circuit lookup, config precedence |
| `AUDIT_PHASE7_REMEDIATION/04_STRATEGY_GENERATION_AUDIT.md` | Strategy generation logic, validation, tests |
| `AUDIT_PHASE7_REMEDIATION/05_PHYSICAL_MODEL_AUDIT.md` | Physics equations, sign conventions, parameters |
| `AUDIT_PHASE7_REMEDIATION/06_MONTE_CARLO_AND_CRN_AUDIT.md` | RNG, CRN design, verification tests |
| `AUDIT_PHASE7_REMEDIATION/07_PAIRED_STATISTICS_AND_CONVERGENCE_AUDIT.md` | Paired stats, convergence, 2-vs-577 resolution |
| `AUDIT_PHASE7_REMEDIATION/08_STRATEGY_RANKING_AND_VALIDATION.md` | Win prob, ranking, regret, validation |
| `AUDIT_PHASE7_REMEDIATION/09_DATABASE_INTEGRITY_AUDIT.md` | Schema, integrity checks, idempotency |
| `AUDIT_PHASE7_REMEDIATION/10_TEST_RESULTS.md` | All 51 test results |
| `AUDIT_PHASE7_REMEDIATION/11_REMEDIATION_CHANGELOG.md` | This file |
| `AUDIT_PHASE7_REMEDIATION/12_FINAL_VALIDATION_REPORT.md` | Final validation report |

---

## Verification Commands

```bash
# Silverstone 52 laps (primary validation)
python simulator_v2.py --circuit "Silverstone" --total_laps 52 --n_sims 100

# Monaco 78 laps (long race test)
python simulator_v2.py --circuit "Monaco" --total_laps 78 --n_sims 50

# Reproducibility test
python simulator_v2.py --circuit Silverstone --total_laps 52 --seed 42
python simulator_v2.py --circuit Silverstone --total_laps 52 --seed 42  # identical

# Different seed → different results
python simulator_v2.py --circuit Silverstone --total_laps 52 --seed 123

# Idempotency test
python fetch_f1db_to_tyre.py  # run twice, second adds 0 rows
```

All verification commands produce expected results as documented in `10_TEST_RESULTS.md`.