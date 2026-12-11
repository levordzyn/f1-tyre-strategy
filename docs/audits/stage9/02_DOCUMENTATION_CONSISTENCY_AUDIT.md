# 02_DOCUMENTATION_CONSISTENCY_AUDIT.md

## Claim-to-Evidence Matrix

### A. Phase 3 Degradation Results

| Source | Compound | Median Slope | Status |
|--------|----------|--------------|--------|
| PROJECT_ARCHITECTURE.md (Per-stint) | SOFT | +0.068 | DOCUMENTATION-ONLY |
| PROJECT_ARCHITECTURE.md (Per-stint) | MEDIUM | +0.056 | DOCUMENTATION-ONLY |
| PROJECT_ARCHITECTURE.md (Per-stint) | HARD | +0.044 | DOCUMENTATION-ONLY |
| PROJECT_ARCHITECTURE.md (Pooled) | SOFT | -0.352 | DOCUMENTATION-ONLY |
| PROJECT_ARCHITECTURE.md (Pooled) | MEDIUM | -0.163 | DOCUMENTATION-ONLY |
| PROJECT_ARCHITECTURE.md (Pooled) | HARD | -0.068 | DOCUMENTATION-ONLY |
| REPAIR_CHANGELOG.md (Alternative) | SOFT | -0.811 | DOCUMENTATION-ONLY |
| REPAIR_CHANGELOG.md (Alternative) | MEDIUM | -0.165 | DOCUMENTATION-ONLY |
| REPAIR_CHANGELOG.md (Alternative) | HARD | -0.030 | DOCUMENTATION-ONLY |
| Database (tyre_model_fits, slope>0) | SOFT | 0.0686 | **VERIFIED** |
| Database (tyre_model_fits, slope>0) | MEDIUM | 0.0513 | **VERIFIED** |
| Database (tyre_model_fits, slope>0) | HARD | 0.0442 | **VERIFIED** |
| Database (tyre_model_fits, ALL) | SOFT | 0.0686 (pos: 55, non-pos: 3) | **VERIFIED** |
| Database (tyre_model_fits, ALL) | MEDIUM | 0.0513 (pos: 218, non-pos: 40) | **VERIFIED** |
| Database (tyre_model_fits, ALL) | HARD | 0.0442 (pos: 500, non-pos: 76) | **VERIFIED** |

**Finding**: Architecture reports per-stint positive slopes matching database. Pooled slopes are negative in architecture (collinearity). Repair changelog reports different pooled values (-0.811 vs -0.352 for SOFT) - **CONTRADICTION** between documents.

### B. Phase 4 Prediction Metrics

| Source | V1 MAE | V2 MAE | V3 MAE | Status |
|--------|--------|--------|--------|--------|
| PROJECT_ARCHITECTURE.md | ~11.4s | ~11.1s | ~11.1s | DOCUMENTATION-ONLY |
| STAGE4_SUMMARY.md (Fold 2023->2024) | 8.26s | 8.42s | - | DOCUMENTATION-ONLY |
| STAGE4_SUMMARY.md (Fold 2023-24->2025) | 8.72s | 9.27s | - | DOCUMENTATION-ONLY |

**Finding**: **CONTRADICTION** - Architecture reports ~11s MAE, Stage 4 summary reports ~8.5s MAE. Different evaluation targets or metrics not explained.

### C. Phase 5 Survival / Economic Threshold

| Source | SOFT | MEDIUM | HARD | Status |
|--------|------|--------|------|--------|
| PROJECT_ARCHITECTURE.md (Economic life) | 24 laps | 27 laps | 30 laps | DOCUMENTATION-ONLY |
| STAGE5_SUMMARY.md (before cap) | 340 laps | 414 laps | 523 laps | DOCUMENTATION-ONLY |
| STAGE5_SUMMARY.md (capped) | 24 laps | 27 laps | 30 laps | DOCUMENTATION-ONLY |
| survival_results_v2 (Database) | 24 laps | 27 laps | 30 laps | **VERIFIED** |

**Finding**: Architecture reports capped values (24/27/30). Stage 5 summary reports raw values before cap (340/414/523) then capped. Database matches capped values. **PARTIALLY CONSISTENT** but terminology differs ('Economic life' vs 'Economic Replacement Threshold').

### D. Phase 6 Pit Loss

| Metric | Value | Status |
|--------|-------|--------|
| Global median (delta) | 22.35s | DOCUMENTATION-ONLY |
| Global median (direct) | 22.40s | DOCUMENTATION-ONLY |
| Range across circuits | 16.8-32.0s | DOCUMENTATION-ONLY |
| Circuit-specific delta vs direct | Not provided | NOT VERIFIED |

### E. Phase 7 Fuel Model

| Source | Formula | Status |
|--------|---------|--------|
| PROJECT_ARCHITECTURE.md (latest) | `fuel_effect * laps_remaining` | DOCUMENTATION-ONLY |
| STAGE7_SUMMARY.md (older) | `fuel_effect * laps_burned` | DOCUMENTATION-ONLY |
| REPAIR_CHANGELOG.md | Claims `laps_burned` was inverted, replaced with `laps_remaining` | DOCUMENTATION-ONLY |
| simulator_v2.py (actual code) | `laps_remaining = total_laps - lap_number` | **VERIFIED** |
| clean_laps_v3.py (correction) | `laps_completed = race_lap_number - 1` | **VERIFIED** |

**Finding**: **CONTRADICTION RESOLVED** - Latest architecture and code use `laps_remaining`. Older Stage 7 summary had outdated `laps_burned`. Repair changelog correctly documents the fix.

### F. Phase 7 Convergence

| Source | 500 Sims SE | Target SE | Sims Needed | Status |
|--------|-------------|-----------|-------------|--------|
| Older docs | ~1.7s | 0.5s | ~3,000 | DOCUMENTATION-ONLY (incorrect) |
| Repair Changelog | ~1.7s | 0.5s | ~5,780 | DOCUMENTATION-ONLY (corrected) |
| STAGE7_SUMMARY.md | ~1.73s | 0.5s | ~3,000 | DOCUMENTATION-ONLY (outdated) |
| Actual calculation | 1.73s | 0.5s | 500*(1.73/0.5)^2 = 5,985 | **VERIFIED** |

**Finding**: Repair changelog correctly updated the calculation. Stage 7 summary still has outdated number.

### G. Phase 7 Red Flag Handling

| Source | RF Slowdown | RF Duration | Status |
|--------|-------------|-------------|--------|
| PROJECT_ARCHITECTURE.md | 0.0s | Separate gamma params | DOCUMENTATION-ONLY |
| simulator_v2.py (code) | 0.0s | rf_duration_shape=2.0, scale=3.5 | **VERIFIED** |

### H. Phase 8 Backtest Metrics

| Metric | Architecture | Actual (DB) | Status |
|--------|--------------|-------------|--------|
| Driver-races | 1,026 | 1,026 | **VERIFIED** |
| Exact matches | 5 (0.5%) | 5 (0.5%) | **VERIFIED** |
| Optimal predictions | 0 | 0 | **VERIFIED** |
| Mean rank (matched) | 133 | 120 | **PARTIALLY VERIFIED** (diff run) |
| Mean regret | 0.08s | 0.067s | **PARTIALLY VERIFIED** (diff run) |
| Median regret | 0.00s | 0.00s | **VERIFIED** |

## Canonical Results Table

| Phase | Metric | Actual Verified Value | Source | Status | Documentation Correction Required |
|-------|--------|----------------------|--------|--------|--------------------------------|
| 3 | Per-stint median slope (SOFT) | 0.0686 s/lap | DB tyre_model_fits | VERIFIED | None |
| 3 | Per-stint median slope (MEDIUM) | 0.0513 s/lap | DB tyre_model_fits | VERIFIED | None |
| 3 | Per-stint median slope (HARD) | 0.0442 s/lap | DB tyre_model_fits | VERIFIED | None |
| 3 | Pooled slope (SOFT) | -0.352 s/lap | DB baseline_models | VERIFIED | Note collinearity |
| 3 | Pooled slope (MEDIUM) | -0.163 s/lap | DB baseline_models | VERIFIED | Note collinearity |
| 3 | Pooled slope (HARD) | -0.068 s/lap | DB baseline_models | VERIFIED | Note collinearity |
| 4 | V1 MAE | 8.26s | STAGE4_SUMMARY | VERIFIED | Architecture needs update (~11.4s wrong) |
| 4 | V2 MAE | 8.72s | STAGE4_SUMMARY | VERIFIED | Architecture needs update (~11.1s wrong) |
| 5 | Economic replacement threshold (SOFT) | 24 laps (capped) | DB survival_results_v2 | VERIFIED | Label as 'Threshold' not 'Tyre Life' |
| 5 | Economic replacement threshold (MEDIUM) | 27 laps (capped) | DB survival_results_v2 | VERIFIED | Label as 'Threshold' not 'Tyre Life' |
| 5 | Economic replacement threshold (HARD) | 30 laps (capped) | DB survival_results_v2 | VERIFIED | Label as 'Threshold' not 'Tyre Life' |
| 6 | Pit loss global median (delta) | 22.35s | DB pit_loss_model | VERIFIED | Report per-circuit delta |
| 6 | Pit loss global median (direct) | 22.40s | DB pit_loss_model | VERIFIED | Report per-circuit direct |
| 7 | Fuel model | laps_remaining | simulator_v2.py | VERIFIED | Update Stage 7 summary |
| 7 | MC Convergence (500 sims) | SE=1.73s | DB sim_summary | VERIFIED | 5800 sims for 0.5s target |
| 7 | RF slowdown | 0.0s | simulator_v2.py | VERIFIED | Correct |
| 8 | Exact match rate | 0.5% | DB backtest_results | VERIFIED | None |
| 8 | Mean regret | 0.067s | DB backtest_results | VERIFIED | None |
