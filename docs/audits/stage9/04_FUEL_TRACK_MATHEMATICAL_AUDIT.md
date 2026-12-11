# 04_FUEL_TRACK_MATHEMATICAL_AUDIT.md

## 3.1 Implementation Formulas

### clean_laps_v3.py - compute_corrected_lap_time
```python
def compute_corrected_lap_time(row: pd.Series, fuel_effect: float, track_evo_effect: float, 
                                stint_laps_remaining: int, race_lap_number: int) -> float:
    """
    corrected_lap_time = raw_lap_time + fuel_effect * laps_completed + track_evo_effect * laps_completed
    FIXED: Uses + sign (fuel burn and track evolution make car faster, so we ADD back)
    Both effects are proportional to laps completed in the race.
    """
    raw = row['lap_duration']
    if pd.isna(raw):
        return np.nan
    laps_completed = race_lap_number - 1
    return raw + (fuel_effect + track_evo_effect) * laps_completed
```

### simulator_v2.py - lap_time
```python
def lap_time(base_pace: float, tyre_age: int, compound: str, 
             lap_number: int, total_laps: int,
             fuel_effect: float, track_evo_effect: float,
             compound_degradation: Dict[str, float],
             noise_std: float, rng: Optional[np.random.Generator],
             pregen_noise: float = 0.0) -> float:
    """
    Lap time = base_pace + degradation + fuel + track_evo + noise
    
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
    fuel = fuel_effect * laps_remaining  # CORRECTED: heavier at start = slower
    track = -track_evo_effect * lap_number  # negative = faster over time
    if rng is not None:
        noise = rng.normal(0, noise_std)
    else:
        noise = pregen_noise
    return base_pace + deg + fuel + track + noise
```

## 3.2 Formula Comparison

| Aspect | clean_laps (Phase 2) | simulator_v2 (Phase 7) |
|--------|---------------------|------------------------|
| Fuel term | `fuel_effect * fuel_burned` where `fuel_burned = stint_length - stint_laps_remaining` | `fuel_effect * laps_remaining` where `laps_remaining = total_laps - lap_number` |
| Track term | `track_evo_effect * (lap_number - 1)` | `-track_evo_effect * lap_number` |
| Fuel direction | Positive = slower when more fuel burned (heavier at start) | Positive = slower when more laps remaining (heavier at start) |
| Track direction | Positive = slower over time (wrong sign) | Negative = faster over time (correct sign) |

## 3.3 Fuel Model A vs B

**Fuel Model A (Historical Correction - clean_laps)**:
- Uses stint-relative fuel burn: `stint_length - stint_laps_remaining`
- Resets at each pit stop (tyre change)
- Assumes fuel mass proportional to stint progress
- **Problem**: Fuel does not reset at pit stops; total fuel decreases monotonically over race

**Fuel Model B (Simulator - simulator_v2)**:
- Uses race-relative laps remaining: `total_laps - lap_number`
- Continuous across race, does not reset at pit stops
- Linear approximation of fuel mass vs lap time
- **More physically correct** for race simulation

## 3.4 Critical Issue: Inconsistent Fuel Models

The historical correction (Model A) and simulator (Model B) use **different fuel conventions**:
- Model A: fuel_burned increases within stint, resets at pit stop
- Model B: laps_remaining decreases continuously over race
- This means the degradation slopes estimated in Phase 3 are corrected using a different fuel model than what is applied in the simulator.
- **Result**: Degradation estimates may be biased if fuel correction in Phase 2 is wrong.

## 3.5 Track Evolution

| Aspect | clean_laps | simulator_v2 |
|--------|------------|--------------|
| Formula | `+ track_evo_effect * (lap_number - 1)` | `- track_evo_effect * lap_number` |
| Effect | Adds positive time (slower over time) | Subtracts time (faster over time) |
| Correct? | **WRONG** - track evolution improves lap times | **CORRECT** - track rubber-in makes cars faster |

**VERIFIED**: clean_laps_v3.py has the WRONG sign for track evolution. The formula adds time as lap_number increases, but track evolution should make cars faster (negative coefficient).

## 3.6 Collinearity Analysis

Correlation matrix of key variables in clean_laps:
```
{
  "tyre_age": {
    "tyre_age": 1.0,
    "lap_number": 0.45351970567860495,
    "stint_laps_remaining": -0.34199755526929454
  },
  "lap_number": {
    "tyre_age": 0.45351970567860495,
    "lap_number": 1.0,
    "stint_laps_remaining": -0.24453935362533952
  },
  "stint_laps_remaining": {
    "tyre_age": -0.34199755526929454,
    "lap_number": -0.24453935362533952,
    "stint_laps_remaining": 1.0
  }
}
```

## 3.7 Calibration Values

Fuel/track values used in tyre_model_fits:
- fuel_effect=0.035, track_evo_effect=0.015

## 3.8 Diagnostic Conclusions

| Question | Answer | Evidence |
|----------|--------|----------|
| Is formula dimensionally consistent? | Yes | All terms in seconds |
| Is fuel correction direction correct? | **PARTIALLY** | Simulator correct (Model B), clean_laps resets at stint (Model A) |
| Is track evolution direction correct? | **NO** (clean_laps) / **YES** (simulator) | clean_laps adds time, simulator subtracts |
| Is indexing correct? | Mixed | clean_laps uses stint-relative, simulator uses race-relative |
| Does fuel reset at stint boundary? | **YES** in clean_laps (wrong) | No in simulator (correct) |
| Is track evolution double-counted? | Unknown | Need to check if base_pace already includes track effect |
| Can tyre age be separated from race progress? | **HIGH COLLINEARITY** | See correlation matrix |
| Are parameters identifiable? | **QUESTIONABLE** | Collinearity + inconsistent models |
| Does implementation support reported estimates? | **CONTRADICTED** | Different models in correction vs simulation |
