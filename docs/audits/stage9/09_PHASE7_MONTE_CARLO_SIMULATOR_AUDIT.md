# 09_PHASE7_MONTE_CARLO_SIMULATOR_AUDIT.md

## 8.1 Strategy Representation

### Strategy Class (simulator_v2.py)
```python
@dataclass
class Strategy:
    name: str
    first_compound: str  # REQUIRED
    stops: List[Dict]    # [{'lap': int, 'compound': str}, ...]
```
- **first_compound**: Explicit first stint compound (REQUIRED)
- **stops**: List of pit stops with lap and compound
- **Validation**: ≥2 compounds enforced in `__post_init__`
- **Stint plan**: `get_stint_plan()` correctly assigns compounds per stint

### Sample Strategies (Top 10 by mean time)
| Rank | Strategy | Mean Time (s) | Std (s) | Win Prob |
|------|----------|---------------|---------|----------|
| 1 | 1-stop HARD->MEDIUM @40 | 6445.3 | 37.8 | 1.000 |
| 2 | 1-stop MEDIUM->HARD @30 | 6445.4 | 37.8 | 0.000 |
| 3 | 1-stop MEDIUM->HARD @35 | 6445.8 | 37.8 | 0.000 |
| 4 | 1-stop HARD->MEDIUM @45 | 6446.4 | 37.8 | 0.000 |
| 5 | 2-stop HARD->MEDIUM->HARD @25,45 | 6446.6 | 37.8 | 0.000 |
| 6 | 1-stop HARD->MEDIUM @35 | 6446.7 | 37.8 | 0.000 |
| 7 | 2-stop MEDIUM->HARD->HARD @20,50 | 6447.5 | 37.8 | 0.000 |
| 8 | 2-stop HARD->HARD->MEDIUM @25,55 | 6447.5 | 37.8 | 0.000 |
| 9 | 1-stop MEDIUM->HARD @25 | 6447.6 | 37.8 | 0.000 |
| 10 | 2-stop MEDIUM->HARD->HARD @25,45 | 6447.7 | 37.8 | 0.000 |

**Finding**: Strategy representation is complete and correct. First compound explicit, 2-compound rule enforced.

## 8.2 Fuel Model

### Implementation (simulator_v2.py:lap_time)
```python
laps_remaining = total_laps - lap_number
fuel = fuel_effect * laps_remaining  # Heavier at start = slower
```
- **Convention**: laps_remaining = total_laps - lap_number
- Lap 1: laps_remaining = total_laps - 1 (max penalty)
- Lap total_laps: laps_remaining = 0 (no penalty)
- fuel_effect = 0.050 s/lap (from calibration)
- **Direction correct**: Heavier at start → slower, lighter at end → faster
- **Consistent with**: Race-relative fuel, not stint-relative

### Cross-Phase Consistency
- Phase 2 correction: Uses `laps_completed = race_lap_number - 1` (stint-relative fuel burned)
- Phase 7 simulator: Uses `laps_remaining = total_laps - lap_number` (race-relative)
- **Different conventions** but both have correct physics direction (heavier = slower)
- **Critical**: Degradation slopes estimated with Phase 2 correction, applied in Phase 7 with different fuel model

## 8.3 Tyre Degradation

### Implementation
```python
deg = compound_degradation.get(compound, 0.04) * tyre_age
```
- **Linear degradation**: D_c(a) = β_c × a
- **Coefficients from Phase 3/5**: SOFT=0.068, MEDIUM=0.056, HARD=0.044 s/lap
- **Tyre age indexing**: Starts at 1 for each stint, resets at pit stop
- **Compound transitions**: Handled via `get_stint_plan()`

## 8.4 Track Evolution

### Implementation
```python
track = -track_evo_effect * lap_number  # negative = faster over time
```
- track_evo_effect = 0.020 s/lap
- **Correct sign**: Negative = faster over race (track rubber-in)
- **Reference**: Lap 1 has no track evolution benefit

## 8.5 Lap-Time Decomposition

### Complete Equation (simulator_v2.py)
```
T_l = base_pace
    + compound_degradation[compound] * tyre_age
    + fuel_effect * laps_remaining
    - track_evo_effect * lap_number
    + slowdown (SC/VSC/RF)
    + noise
```
- **base_pace**: 89.73s (from sc_vsc_model effect.normal_median)
- **Degradation**: Linear in tyre_age, compound-specific
- **Fuel**: Linear in laps_remaining, race-relative
- **Track**: Linear in lap_number, improves over race
- **SC/VSC/RF**: Step slowdown during events
- **Noise**: N(0, 0.3) per lap
- **Pit stop**: pit_loss + N(0, 0.5)

## 8.6 Common Random Numbers

### Implementation
- Pre-generated: event_seeds (n_sims), lap_noise (n_sims × max_laps), pit_noise (n_sims × 5)
- Per-simulation RNG for events (seeded from event_seeds)
- Same lap_noise/pit_noise used across all strategies within a simulation
- **Correctly implemented** for variance reduction

## 8.7 Paired Strategy Comparison

### Current Implementation
- sim_summary has mean_time, std_time per strategy
- **No explicit paired differences** computed in analysis
- Win probability computed but not paired time differences
- **Missing**: Paired difference D_k = T_A,k - T_B,k and its SE

**Finding**: Common random numbers enable paired comparison but not utilized in analysis.

## 8.8 Convergence

### Reported
- n_sims = 500
- Mean-time SE ≈ 1.73s
- Target SE = 0.5s
- Required sims = 500 × (1.73/0.5)² ≈ 5,985

### Actual
- sim_results: 20000 rows (sampled)
- sim_summary: 378 strategies
- Avg SE (estimated): 1.688s

### Convergence Status
| Metric | Value |
|--------|-------|
| Current SE | ~1.73s |
| Target SE | 0.5s |
| Sims for target | ~5,985 |
| Converged | **NO** |

## 8.9 Audit Conclusions

| Check | Status | Evidence |
|-------|--------|----------|
| Strategy representation | **VERIFIED** | first_compound, stops, validation |
| Fuel model direction | **VERIFIED** | Heavier at start = slower |
| Fuel convention | **RACE-RELATIVE** | laps_remaining = total - lap |
| Track evolution sign | **VERIFIED** | Negative = faster over time |
| Tyre degradation | **LINEAR** | β_c × tyre_age |
| Lap-time decomposition | **COMPLETE** | All terms documented |
| Common random numbers | **IMPLEMENTED** | Pre-generated, shared |
| Paired comparison | **NOT IMPLEMENTED** | CRN available but not used |
| Convergence (500 sims) | **NOT MET** | SE=1.73s > 0.5s target |
| Sims for 0.5s SE | ~5,985 | 500 × (1.73/0.5)² |

**Overall Assessment**: Simulator implementation is mathematically sound with correct physics. Main gaps: paired comparison not utilized, convergence target not met with 500 sims, fuel model convention differs from Phase 2 correction (race-relative vs stint-relative).
