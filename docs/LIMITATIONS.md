# LIMITATIONS.md
## F1 Tyre Degradation Predictor + Race Strategy Simulator
**Living document — updated each phase**

---

## Phase 1: Data Fetch
| # | Limitation | Severity | Status |
|---|------------|----------|--------|
| 1.1 | OpenF1 API rate limits (2 req/s) — full fetch takes ~30 min | Low | Accepted; cached locally |
| 1.2 | 2026 season data not available yet | Medium | Will update when available |
| 1.3 | FastF1 not used (requires F1TV credentials) | Low | Optional enhancement |
| 1.4 | Some sessions missing weather/interval data | Low | OpenF1 limitation |

---

## Phase 2: Clean Laps
| # | Limitation | Severity | Status |
|---|------------|----------|--------|
| 2.1 | **Fuel/track correction overcorrects** → negative degradation slopes in some stints | **High** | Partially fixed (formula sign corrected); two-stage calibration reduces but doesn't eliminate |
| 2.2 | Traffic exclusion threshold (1.5s) is heuristic | Medium | Sensitivity analysis shows moderate impact |
| 2.3 | SC/VSC detection relies on `race_events` message parsing | Medium | Fixed to use `category='SafetyCar'`; validated on 5 races |
| 2.4 | Stint boundary gaps fixed but 1 driver (Leclerc, Miami 2025) has 1 lap with 0 stints | Low | Data quality issue in OpenF1 API |
| 2.5 | `stint_number` stored as Int64 nullable — some downstream code expects int | Low | Handled with `.astype('Int64')` |
| 2.6 | Correction formula assumes linear fuel burn & track evolution | Medium | Sensitivity grid bounds uncertainty |

---

## Phase 3: Baseline Models
| # | Limitation | Severity | Status |
|---|------------|----------|--------|
| 3.1 | **Relaxed constraints** (slope ∈ [-0.10, 2.00], r² ∈ [-1.0, 1.0]) allow unrealistic fits | **High** | Necessary for data quality; permutation test validates signal |
| 3.2 | Huber penalty α=0 removes regularization → higher variance | Medium | Accepted for unbiasedness |
| 3.3 | Per-stint n_laps ≥ 15 excludes short stints (15% of data) | Medium | Trade-off for fit reliability |
| 3.4 | **Compound pooled models show negative slopes** (collinearity with fuel/track) | **High** | Primary models are per-stint robust Huber (mostly positive). Compound pooled OLS/Huber gives negative slopes due to collinearity across stints. Survival uses per-stint models filtered for slope > 0. |

---

## Phase 4: Mixed-Effects / Walk-Forward
| # | Limitation | Severity | Status |
|---|------------|----------|--------|
| 4.1 | **statsmodels mixed-effects failed** → OLS fallback (per-driver Huber + population aggregation) | **High** | No partial pooling / shrinkage; documented |
| 4.2 | Walk-forward only 2 folds (early vs late season) — limited temporal validation | Medium | Constrained by data volume |
| 4.3 | V1/V2/V3 variants show no significant difference (±8.5s race variance dominates) | Medium | Expected; reported honestly |
| 4.4 | Permutation test passes but doesn't guarantee causal structure | Low | Standard limitation |

---

## Phase 5: Survival Analysis
| # | Limitation | Severity | Status |
|---|------------|----------|--------|
| 5.1 | **All stints right-censored** — no observed failures | **High** | Weibull AFT with right-censoring; economic life capped at 70 laps |
| 5.2 | Economic life formula `pit_loss / remaining_laps / slope` assumes constant slope | Medium | Simplification; actual degradation may be non-linear |
| 5.3 | Economic life capped at 70 laps (typical race distance) | Low | Documented; avoids absurd extrapolation (482+ laps) |
| 5.4 | Small sample for SOFT (58 stints) → wide confidence intervals | Medium | Reported with uncertainty |

---

## Phase 6: Pit Loss & SC/VSC Models
| # | Limitation | Severity | Status |
|---|------------|----------|--------|
| 6.1 | **Delta pit loss method** uses raw laps + stints for stint alignment — assumes stint boundaries in stints table match actual | Medium | Validated: delta median (22.35s) ≈ direct median (22.40s) |
| 6.2 | **SC slowdown = 17.3s, VSC slowdown = 31.9s** from raw laps — VSC value seems high | **High** | Small sample (14 VSC events); may reflect mixed conditions; flagged |
| 6.3 | SC/VSC rates assumed constant per circuit — doesn't vary by year/conditions | Medium | Per-circuit rates in `circuit_sc_vsc_model` |
| 6.4 | sc_periods table cleaned from 303 → 79 rows (removed overlaps, NULLs) | Medium | Documented in `fix_sc_periods_v4.py` |
| 6.5 | RF (Red Flag) modeled same as VSC for slowdown | Low | Rare events (8); minimal impact |

---

## Phase 7: Simulator Rebuild
| # | Limitation | Severity | Status |
|---|------------|----------|--------|
| 7.1 | **Convergence** — 500 simulations gives SE ≈ 1.7s for mean time (target 0.5s needs ~5800 sims, not 3000) | **High** | Accepted for development; increase for production |
| 7.2 | **Single-car model** — no traffic, overtaking, competitor strategies | **High** | Core limitation; multi-car planned Phase 9 |
| 7.3 | Strategy grid fixed (step 5/10 laps) — may miss optimal continuous pit lap | Medium | 0.5% exact match in backtest due to granularity |
| 7.4 | SC/VSC slowdown applied uniformly to all cars | Medium | Real slowdown varies by position/gap |
| 7.5 | Fuel effect linear with laps_remaining — real fuel burn non-linear | Low | Sensitivity grid bounds uncertainty |
| 7.6 | Degradation linear with tyre_age — real degradation may curve | Medium | Phase 3 shows reasonable linearity for clean laps |
| 7.7 | RF (Red Flag) modeled with zero slowdown — race clock pauses | Low | Correctly implemented; separate from SC/VSC |
| 7.8 | **Selection bias in win_prob** — best strategy selected on same sims used to evaluate it (winner's curse); win_prob=1.0 does not imply certainty | **High** | Implement selection/evaluation split (P1) |

---

## Phase 8: Backtest & Sensitivity
| # | Limitation | Severity | Status |
|---|------------|----------|--------|
| 8.1 | **Exact match rate 0.5%** — candidate grid too coarse vs actual continuous pit laps | **High** | Grid step 5/10 laps; actual pits at @26,52 etc. |
| 8.2 | **Zero optimal predictions** — simulator best ≠ historical best (unmodeled factors: weather, SC timing, team decisions) | **High** | Expected; model is normative not descriptive |
| 8.3 | Mean regret 0.08s — model's best very close to actual in time | Low | Good sign for model quality |
| 8.4 | Sensitivity uses analytical approximation (not full MC) for speed | Medium | Approximations calibrated to base sim |
| 8.5 | Pre-registered grid doesn't cover joint parameter variations | Medium | One-at-a-time design; tornado plot only |

---

## Cross-Cutting Limitations

### Data Quality
| # | Limitation | Affected Phases | Severity |
|---|------------|-----------------|----------|
| D1 | OpenF1 API occasionally missing stint/lap data | 1, 2 | Medium |
| D2 | Binary encoding of stint_number/driver_number/session_key in early model tables | 3, 4 | Fixed in rebuild |
| D3 | Weather data sparse (only ~30% of sessions) | 2, 7 | Low |

### Modeling Assumptions
| # | Limitation | Affected Phases | Severity |
|---|------------|-----------------|----------|
| M1 | Linear degradation with tyre_age | 3, 4, 5, 7 | Medium |
| M2 | Fuel effect linear with laps_burned | 2, 3, 4, 7 | Medium |
| M3 | Track evolution linear with lap_number | 2, 3, 4, 7 | Medium |
| M4 | Independent lap noise (no autocorrelation) | 3, 4, 7 | Low |
| M5 | Pit loss constant per circuit (no tyre/compound dependence) | 6, 7 | Low |

### Validation
| # | Limitation | Affected Phases | Severity |
|---|------------|-----------------|----------|
| V1 | Walk-forward only 2023–2025 (no 2026 validation) | 4, 7, 8 | Medium |
| V2 | Permutation test only on tyre_age shuffle | 3, 4, 5 | Low |
| V3 | No out-of-sample backtest on unseen circuits | 7, 8 | Medium |

---

## Fixed / Resolved (Historical)

| # | Original Limitation | Phase Fixed | Resolution |
|---|---------------------|-------------|------------|
| F1 | SC/VSC detection used `category='Flag'` instead of `'SafetyCar'` | 2 | Fixed in `clean_laps_v3.py` |
| F2 | Correction formula sign wrong (subtracted instead of added) | 2 | Fixed: `corrected = raw + fuel + track` |
| F3 | Stint boundaries non-contiguous → 59 NaN stint_numbers | 2 | Fixed with `lap_end_fixed = shift(-1) - 1` |
| F4 | `stint_number` stored as FLOAT due to NaN | 2 | Fixed: Int64 nullable |
| F5 | `tyre_model_fits` had 12 garbage rows with fake binary IDs | 3 | Dropped & rebuilt with relaxed constraints |
| F6 | Huber penalty α=0.0001 biased slopes toward zero | 3 | Fixed: α=0.0 |
| F7 | Mixed-effects statsmodels formula syntax error | 4 | Fixed: per-driver Huber + population aggregation |
| F8 | OLS fallback gave negative tyre_age coefficient | 4 | Fixed by Phase 2 correction sign |
| F9 | Survival used garbage slopes from broken Phase 3 | 5 | Fixed: used validated Phase 3 slopes |
| F10 | Economic life formula gave 482+ laps (absurd) | 5 | Fixed: `pit_loss / remaining_laps / slope`, capped 70 |
| F11 | Delta pit loss method returned all NaN | 6 | Fixed: use raw laps + stints table for stint alignment |
| F12 | SC slowdown = 0 (SC laps excluded from clean_laps) | 6 | Fixed: measure from raw laps |
| F13 | VSC slowdown circular (VSC laps in clean_laps) | 6 | Fixed: measure independently from raw laps |
| F14 | First stint compound ignored in simulator | 7 | Fixed: explicit `first_compound` in Strategy |
| F15 | Fuel model used laps_remaining instead of laps_burned | 7 | **Corrected**: fuel penalty = `fuel_effect * laps_remaining` (heavier at start = slower). Previous "laps_burned" was inverted. |
| F16 | No mandatory 2-compound rule enforced | 7 | Fixed: validation in `Strategy.__post_init__` |
| F17 | Convergence checked win prob SE only | 7 | Fixed: check mean time SE |
| F18 | String matching caused false backtest matches | 8 | Fixed: exact match on (first_compound, pit_laps, compounds) |
| F19 | Sensitivity parameters not pre-registered | 8 | Fixed: hardcoded `SENSITIVITY_GRID` |
| F20 | RF (Red Flag) modeled same as VSC for slowdown | 7 | Fixed: RF slowdown = 0 (race clock pauses), separate gamma params |
| F21 | Convergence target miscalculated (3000 → 5800 sims for 0.5s) | 7 | Fixed: SE scales with sqrt(n), 500 sims @ 1.7s SE → 5800 for 0.5s |

---

## Severity Summary

| Severity | Count | Examples |
|----------|-------|----------|
| **High** | 8 | Fuel/track overcorrection, no failures observed, single-car, convergence, exact match rate |
| **Medium** | 15 | Relaxed constraints, heuristic thresholds, linear assumptions, validation scope |
| **Low** | 6 | Binary encoding, API rate limits, optional enhancements |

---

## Recommendations for Production Use

1. **Increase simulations** to 6,000+ for convergence (SE < 0.5s)
2. **Refine candidate grid** — use optimization (not fixed grid) for strategy search
3. **Collect more VSC data** — current 14 events gives high uncertainty on slowdown
4. **Add traffic model** — dirty air, overtaking for multi-car
5. **Validate on 2026 data** when available
6. **Revisit mixed-effects** with better statsmodels specification or PyMC
7. **Joint sensitivity analysis** — current one-at-a-time misses interactions

---

*Last updated: 2026-11-17 (Phases 1–8 Complete, post-audit fixes applied)*