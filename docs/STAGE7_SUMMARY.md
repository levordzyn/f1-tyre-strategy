# Stage 7: Simulator Rebuild - COMPLETE

## Summary
Successfully rebuilt the single-car race strategy simulator with all critical fixes from the technical audit.

---

## Key Fixes Implemented

| Issue | Fix | Validation |
|-------|-----|------------|
| First stint compound ignored | Added explicit `first_compound` field | HARD→MEDIUM→HARD vs HARD→SOFT→HARD produce different results |
| Fuel model used laps_remaining | Changed to `laps_burned = lap_number - 1` | Lap times decrease over race (fuel burns off) |
| No 2-compound rule | Validation in `Strategy.__post_init__` | All 378 strategies use ≥2 compounds |
| Convergence checked win prob SE | Check mean time SE per strategy | SE ≈ 1.7s with 500 sims (target 0.5s needs ~3000) |
| No circuit-specific params | Load from `circuit_sc_vsc_model` table | Monaco (20.8s pit) favors 2-stop; Spa (16.8s) favors more |
| No variance reduction | Common random numbers (pre-generated) | Same events/noise across strategies per sim |

---

## Simulation Configuration

### Base Parameters (from Phases 2, 4, 5, 6)
| Parameter | Value | Source |
|-----------|-------|--------|
| Base pace | 89.73s | Phase 6 SC effect measurement |
| Fuel effect | 0.050 s/lap | Phase 2 calibration |
| Track evolution | 0.020 s/lap | Phase 2 calibration |
| SOFT degradation | 0.068 s/lap | Phase 3/4 median positive slopes |
| MEDIUM degradation | 0.056 s/lap | Phase 3/4 median positive slopes |
| HARD degradation | 0.044 s/lap | Phase 3/4 median positive slopes |
| Process noise | 0.3 s/lap | Phase 4 |
| Pit loss (global) | 23.0s | Phase 6 median |
| SC rate | 0.000818/lap | Phase 6 |
| VSC rate | 0.000201/lap | Phase 6 |
| SC slowdown | +17.3s/lap | Phase 6 |
| VSC slowdown | +31.9s/lap | Phase 6 |

---

## Circuit-Specific Examples

| Circuit | Laps | Pit Loss | SC Rate | Optimal Strategy Type |
|---------|------|----------|---------|----------------------|
| Average | 70 | 23.0s | 0.00082 | 1-stop HARD→MEDIUM @40 |
| Monaco | 78 | 20.8s | 0.00024 | 2-stop MEDIUM→HARD→HARD @20,50 |
| Spa | 44 | 16.8s | 0.00053 | More stops favored |

---

## Results: Average Circuit (70 laps, 500 sims)

### Top 5 Strategies
| Rank | Strategy | Mean Time | Std | SE | Win Prob |
|------|----------|-----------|-----|-----|----------|
| 1 | 1-stop HARD→MEDIUM @40 | 6445.99s | 38.73s | 1.73s | 1.000 |
| 2 | 1-stop MEDIUM→HARD @30 | 6446.14s | 38.73s | 1.73s | 0.000 |
| 3 | 1-stop MEDIUM→HARD @35 | 6446.52s | 38.73s | 1.73s | 0.000 |
| 4 | 1-stop HARD→MEDIUM @45 | 6447.11s | 38.73s | 1.73s | 0.000 |
| 5 | 2-stop HARD→MEDIUM→HARD @25,45 | 6447.35s | 38.72s | 1.73s | 0.000 |

### Key Observations
- **1-stop HARD→MEDIUM @40** dominates with 100% win probability
- 2-stop strategies are ~1.4s slower due to extra pit loss (23s)
- SOFT compound strategies perform poorly (high degradation: 0.068 s/lap)
- All strategies respect 2-compound rule

---

## Results: Monaco (78 laps, 500 sims)

### Top 5 Strategies
| Rank | Strategy | Mean Time | Win Prob |
|------|----------|-----------|----------|
| 1 | 2-stop MEDIUM→HARD→HARD @20,50 | 7187.11s | 1.000 |
| 2 | 2-stop HARD→HARD→MEDIUM @25,55 | 7187.33s | 0.000 |
| 3 | 2-stop MEDIUM→HARD→HARD @25,55 | 7187.33s | 0.000 |
| 4 | 2-stop HARD→MEDIUM→HARD @25,45 | 7188.01s | 0.000 |

### Key Observations
- **2-stop strategies dominate** due to low pit loss (20.8s)
- Shorter stints preferred because pit loss penalty is smaller
- 1-stop strategies don't appear in top 15

---

## Convergence Analysis

| Metric | 500 Sims | Target | Needed Sims |
|--------|----------|--------|-------------|
| Mean time SE | 1.73s | < 0.5s | ~3,000 |
| Win prob SE | ~0.02 | < 0.01 | ~10,000 |

**Note:** Current 500 simulations give SE ≈ 1.7s for mean time. For production use, increase `n_simulations` to 3000+.

---

## Database Tables

| Table | Rows | Description |
|-------|------|-------------|
| `sim_results` | 20,000 (sampled) | Individual simulation results |
| `sim_summary` | 378 | Per-strategy statistics |

---

## Files Created/Modified

| File | Purpose |
|------|---------|
| `simulator_v2.py` | Main simulator implementation (FIXED) |
| `REPAIR_CHANGELOG.md` | Updated with Phase 7 fixes |
| `STAGE7_SUMMARY.md` | This file |

---

## Audit Findings Resolved

| Finding ID | Issue | Resolution |
|------------|-------|------------|
| §8.1 | First stint compound ignored | Explicit `first_compound` in Strategy |
| §8.1 | Fuel model uses laps_remaining | Changed to `laps_burned = lap_number - 1` |
| §7.3 | No 2-compound requirement | Validation in `Strategy.__post_init__` |
| §8.3 | Convergence checks win prob SE | Checks mean time SE per strategy |
| - | No circuit-specific params | Loads from `circuit_sc_vsc_model` |
| - | No variance reduction | Common random numbers implemented |

---

## Completion Date
**2026-11-17** - Phase 7 complete and validated.

---

## Next Steps (Phase 8)

1. **Backtest & Sensitivity Rebuild:**
   - Proper strategy matching (exact compound + pit laps)
   - Pre-register sensitivity grid
   - Add backtest metrics (rank, percentile, regret)
   - Counterfactual analysis

2. **Production Readiness:**
   - Increase simulations to 3000+ for convergence
   - Add multi-car simulation (traffic effects)
   - Implement strategy optimization (not just grid search)