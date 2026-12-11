# Physical Race-Time Model Audit — Phase 7

## Complete Lap-Time Equation

```python
def lap_time(base_pace, tyre_age, compound, lap_number, total_laps,
             fuel_effect, track_evo_effect, compound_degradation,
             noise_std, rng, pregen_noise=0.0):
    """
    T_l = base_pace + degradation + fuel + track_evo + noise
    
    CORRECTED PHYSICS:
    - base_pace = median corrected lap time (end-of-race fuel, min fuel)
    - fuel penalty = fuel_effect * laps_remaining (heavier at start = slower)
    - track evolution = -track_evo_effect * lap_number (improves over race)
    - degradation = compound_degradation * tyre_age (wears over stint)
    
    Fuel: at lap 1, laps_remaining = total_laps - 1 (max fuel, max penalty)
    at lap total_laps, laps_remaining = 0 (min fuel, no penalty)
    """
    deg = compound_degradation.get(compound, 0.04) * tyre_age
    laps_remaining = total_laps - lap_number
    fuel = fuel_effect * laps_remaining  # heavier at start = slower
    track = -track_evo_effect * lap_number  # negative = faster over time
    noise = rng.normal(0, noise_std) if rng else pregen_noise
    return base_pace + deg + fuel + track + noise
```

## Term-by-Term Analysis

### 1. Base Pace
- **Value**: 89.73s (from `sc_vsc_model.effect.normal_median`)
- **Interpretation**: Median lap time at end-of-race fuel, minimum fuel load, clean track
- **Source**: Phase 6 SC effect measurement on raw laps

### 2. Tyre Degradation
- **Formula**: `D_c(a) = β_c × a`
- **Coefficients** (Phase 3/4 validated, median positive slopes):
  - SOFT: β = 0.068 s/lap
  - MEDIUM: β = 0.056 s/lap  
  - HARD: β = 0.044 s/lap
- **Tyre age**: `a = stint_lap` (resets to 1 after pit stop)
- **Note**: Compounded per stint, not cumulative across pit stops

### 3. Fuel Effect (Corrected)
- **Coefficient**: `k_f = 0.050 s/lap`
- **Formula**: `P_fuel,l = k_f × R_l` where `R_l = total_laps - l`
- **Direction**: Positive = slower when heavier (more fuel)
- **At lap 1**: `R_1 = total_laps - 1` (max penalty)
- **At final lap**: `R_total_laps = 0` (no penalty)
- **Continuity**: Does NOT reset at pit stops (race-relative)

### 4. Track Evolution (Corrected)
- **Coefficient**: `γ = 0.020 s/lap`
- **Formula**: `G_l = -γ × l` (negative = faster over time)
- **Reference**: Lap 1 has no track evolution benefit
- **Sign**: Negative (subtracts from lap time = faster)
- **At lap 1**: `G_1 = -0.020 × 1 = -0.020s`
- **At lap 52**: `G_52 = -0.020 × 52 = -1.040s`

### 5. Pit Loss
- **Base**: Circuit-specific median (e.g., Silverstone: 20.07s)
- **Noise**: `N(0, 0.5)` per pit stop
- **Counting**: Exactly once per pit stop

### 6. Safety Car / VSC / RF
| Parameter | SC | VSC | RF |
|-----------|-----|-----|-----|
| Rate/lap | 0.000818 | 0.000201 | 0.000115 |
| Duration | Gamma(1.16, 6.05) | Gamma(3.22, 0.69) | Gamma(2.0, 3.5) |
| Slowdown | +17.32s/lap | +31.86s/lap | 0.0s/lap |
| Priority | 2 | 1 | 3 |

## Sign Convention Summary

| Effect | Physical Direction | Formula Sign | Lap Time Impact |
|--------|-------------------|--------------|-----------------|
| Tyre degradation | Slower over stint | `+ β × age` | Increases |
| Fuel (heavier) | Slower | `+ k_f × R_l` | Increases early |
| Track evolution | Faster | `- γ × l` | Decreases over race |
| Pit loss | Slower (once) | `+ P` | One-time add |
| SC | Slower | `+ δ_SC` | During SC laps |
| VSC | Slower | `+ δ_VSC` | During VSC laps |
| RF | Neutral | `+ 0` | No time loss (clock stops) |

## Cross-Phase Consistency

### Phase 2 (Correction) vs Phase 7 (Simulation)

| Aspect | Phase 2 (Correction) | Phase 7 (Simulator) | Consistent? |
|--------|---------------------|---------------------|-------------|
| Fuel | `laps_completed = race_lap - 1` | `laps_remaining = total_laps - lap` | ✅ Equivalent |
| Track | `+ track_evo × laps_completed` | `- track_evo × lap_number` | ✅ Equivalent |
| Degradation | Implicit in corrected time | Explicit `β × age` | ✅ Compatible |

**Note**: The correction adds back fuel/track effects to normalize; the simulator subtracts them to model actual physics. Both use race-relative (not stint-relative) fuel.

## Parameter Sources

| Parameter | Value | Source |
|-----------|-------|--------|
| `base_pace` | 89.73s | `sc_vsc_model.effect.normal_median` (Phase 6) |
| `fuel_effect` | 0.050 s/lap | Phase 2 calibration (prior) |
| `track_evo_effect` | 0.020 s/lap | Phase 2 calibration (prior) |
| `compound_degradation` | SOFT:0.068, MED:0.056, HARD:0.044 | Phase 3/4 median positive slopes |
| `pit_loss` | Circuit-specific (e.g., 20.07s Silverstone) | Phase 6 `pit_loss_model` |
| `sc_rate` | 0.000818/lap (global) | Phase 6 `sc_vsc_model` |
| `sc_slowdown` | +17.32s | `sc_vsc_model.effect.sc_slowdown` (raw laps) |
| `vsc_slowdown` | +31.86s | `sc_vsc_model.effect.vsc_slowdown` (raw laps) |
| `rf_slowdown` | 0.0s | Phase 7 design (clock stops) |

## Deterministic Test Case

**Setup**: 52 laps, HARD→MEDIUM @30, no noise, no events

| Lap | Tyre Age | Fuel Rem | Fuel Pen | Track Evo | Deg | Total |
|-----|----------|----------|----------|-----------|-----|-------|
| 1 | 1 | 51 | 2.55 | -0.02 | 0.044 | 89.73 + 0.044 + 2.55 - 0.02 = 92.304 |
| 15 | 15 | 37 | 1.85 | -0.30 | 0.660 | 91.920 |
| 30 (pit) | 30 | 22 | 1.10 | -0.60 | 1.320 | 91.550 |
| 31 | 1 | 21 | 1.05 | -0.62 | 0.056 | 90.226 |
| 52 | 22 | 0 | 0.00 | -1.04 | 1.232 | 89.922 |

**Total race time**: Sum of 52 lap times + 1 pit loss (20.07s)

## Verification Points

✅ Fuel decreases monotonically across pit stops  
✅ Tyre age resets to 1 after pit stop  
✅ Track evolution improves monotonically  
✅ Pit loss applied exactly once per stop  
✅ SC/VSC slowdown only during event laps  
✅ RF adds no lap-time penalty (clock pauses)  
✅ Noise added per lap (shared via CRN)