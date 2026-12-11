# 06_PHASE4_MODEL_AND_VALIDATION_AUDIT.md

## 5.1 Estimator Classification

### mixed_effects_results table
- (4, 'mixed_effects', '{"mixed_effects": {"driver_random_effects": {"n_drivers": 29, "tyre_age_slope_mean": 0.10550739451215228, "tyre_age_slope_std": 0.2231939126487732, "compound_MEDIUM_mean": -4.520658442732457, "compound_SOFT_mean": -3.9025896193298433, "laps_completed_mean": -0.16510629979763025, "intercept_mean": 93.48502548289339, "intercept_std": 5.243255097872462}}, "compound_models": {"SOFT": {"tyre_age_coef": -0.010315124951133481, "laps_completed_coef": -0.041541631087621544, "intercept": 80.99949858121974, "n_samples": 1050}, "MEDIUM": {"tyre_age_coef": 0.07598672586373832, "laps_completed_coef": -0.15350924842569472, "intercept": 88.05960318325805, "n_samples": 5253}, "HARD": {"tyre_age_coef": 0.08223204757914027, "laps_completed_coef": -0.18748796577792248, "intercept": 94.12873939461313, "n_samples": 13454}}, "walkforward": {"train_[np.int64(2023)]_test_2024": {"train_years": ["2023"], "test_year": "2024", "mae": 8.258606063524196, "rmse": 10.031863388913441, "baseline_mae": 8.417830454545454, "improvement": 0.15922439102125807, "n_train": 7343, "n_test": 8800, "coefficients": [0.024822562579205208, -4.8112788688045605, -8.73429826342267, -0.11354387459713089], "intercept": 92.29261034059459}, "train_[np.int64(2023), np.int64(2024)]_test_2025": {"train_years": ["2023", "2024"], "test_year": "2025", "mae": 8.71899337645588, "rmse": 9.655054179040313, "baseline_mae": 9.266605146651909, "improvement": 0.5476117701960295, "n_train": 16143, "n_test": 3614, "coefficients": [0.04154103184254187, -4.435155061822628, -7.402676669446031, -0.1446112529005863], "intercept": 93.35695336373806}}}', '2026-11-17 04:39:21')

### walkforward_results table

**Classification**: The implementation uses **per-driver Huber regression + population aggregation** (not a true mixed-effects model). The `mixed_effects_results` table contains 1 row with OLS fallback parameters. No true random-effects model with partial pooling was fitted.

## 5.2 Random-Effects Formulation

**Not Implemented**: No variance components, no random effects covariance structure, no partial pooling.
The 'mixed-effects' label is misleading - it's per-driver fixed-effects regression aggregated post-hoc.

## 5.3 Walk-Forward Methodology

### Documented Folds
1. Train: 2023 races, Test: 2024 races
2. Train: 2023-2024 races, Test: 2025 races

### walkforward_results

**Finding**: Only 2 folds. No evidence that fuel/track calibration, exclusion thresholds, or hyperparameters were re-fit within each fold. Risk of leakage through cached tables.

## 5.4 Metric Reconciliation

| Source | Metric | V1 | V2 | V3 | Notes |
|--------|--------|----|----|----|-------|
| PROJECT_ARCHITECTURE.md | MAE | ~11.4s | ~11.1s | ~11.1s | ~11s aggregate |
| STAGE4_SUMMARY.md (Fold 1) | MAE | 8.26s | 8.42s | - | 2023->2024 |
| STAGE4_SUMMARY.md (Fold 2) | MAE | 8.72s | 9.27s | - | 2023-24->2025 |

**Finding**: **CONTRADICTION** - Architecture reports ~11s MAE, Stage 4 summary reports ~8.5s MAE.
The difference (~2.5s) is substantial. Possible explanations:
- Different target variables (lap-time vs stint-curve vs race-time)
- Different evaluation populations
- Architecture MAE may be aggregate across different compounds/horizons
- No documentation explains which MAE is which

## 5.5 Statistical Comparison

No bootstrap confidence intervals found in database. The Stage 4 summary reports CI: -0.29 (-2.12, +3.91) for V2 vs V1 difference.
But no bootstrap results stored in database for verification.

## 5.6 Minimum Validation Requirements

| Requirement | Status | Evidence |
|-------------|--------|----------|
| Performance by season | NOT VERIFIED | No breakdown in DB |
| Performance by circuit | NOT VERIFIED | No breakdown in DB |
| Performance by compound | NOT VERIFIED | No breakdown in DB |
| Performance by tyre age | NOT VERIFIED | No breakdown in DB |
| Performance by driver | NOT VERIFIED | No breakdown in DB |
| Performance by stint length | NOT VERIFIED | No breakdown in DB |
| Performance by prediction horizon | NOT VERIFIED | No breakdown in DB |
| Leave-one-circuit-out | NOT DONE | Only 2-fold temporal split |
| Bootstrap resampling | NOT VERIFIED | CI reported but no bootstrap data in DB |

## 5.7 Audit Conclusions

| Check | Status | Evidence |
|-------|--------|----------|
| True mixed-effects model | **NOT IMPLEMENTED** | Per-driver Huber + aggregation only |
| Random effects / partial pooling | **NOT IMPLEMENTED** | No variance components |
| Walk-forward folds | **2 FOLDS** | 2023->2024, 2023-24->2025 |
| Temporal leakage prevention | **PARTIALLY VERIFIED** | Temporal split but cached tables risk |
| MAE metrics consistent | **CONTRADICTED** | ~11s (arch) vs ~8.5s (stage4) |
| Bootstrap CI | **NOT VERIFIED** | CI reported but no data in DB |
| Multi-dimensional validation | **NOT DONE** | Only aggregate MAE reported |
| Leave-one-circuit-out | **NOT DONE** | Only 2 temporal folds |

**Overall Assessment**: The Phase 4 validation is minimal. The 'mixed-effects' label is incorrect. The MAE discrepancy between documents needs resolution. Validation coverage is insufficient for claimed model quality.
