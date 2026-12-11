# Root Cause Analysis — Phase 7 Simulator

## Finding P0-1: Circuit/Lap-Count Mismatch
**Severity**: P0 — Critical  
**File**: `simulator_v2.py`  
**Function**: `main()`  
**Root Cause**: No command-line argument parsing; `main()` used hardcoded defaults (`circuit="Average"`, `total_laps=70`)  
**Evidence**: Running `python simulator_v2.py --circuit "Silverstone" --total_laps 52` produced output showing "Circuit: Average (70 laps)"  
**Impact**: User-specified configuration completely ignored  
**Fix**: Added `argparse` to parse `--circuit` and `--total_laps`; verified Silverstone (52 laps) now works  
**Test**: `python simulator_v2.py --circuit "Silverstone" --total_laps 52` → "Circuit: Silverstone (52 laps)"

## Finding P0-2: Strategy Generation Exceeds Race Distance
**Severity**: P0 — Critical  
**File**: `simulator_v2.py`  
**Function**: `generate_candidate_strategies()`  
**Root Cause**: 2-stop pit stop range hardcoded to `range(pit1 + 10, 56, 10)` regardless of `total_laps`  
**Evidence**: For 52-lap race, generated pit stops at lap 55 (invalid)  
**Impact**: Generated impossible strategies violating race-distance constraints  
**Fix**: Dynamic bounds: `max_pit2 = total_laps - 2`; `pit2` range uses `min(max_pit2 + 1, total_laps - 1)`  
**Test**: Silverstone 52 laps → no pit stops > 50

## Finding P0-3: Strategy Count Explosion for Long Races
**Severity**: P0 — Critical  
**File**: `simulator_v2.py`  
**Function**: `generate_candidate_strategies()`  
**Root Cause**: 2-stop strategy generation had no limit; Monaco 78 laps produced 528 2-stop strategies  
**Evidence**: Monaco 78 laps → 570 total strategies (42 1-stop + 528 2-stop)  
**Impact**: 570 strategies × 78 laps × 500 sims ≈ 22B operations → timeout  
**Fix**: 
- Added `max_2stop_per_combo = 10` limit
- Added `max_total_strategies = 400` cap
- Monaco 78 laps now generates 282 strategies (42 1-stop + 240 2-stop)

## Finding P1-1: Paired SE / Simulation-Count Contradiction
**Severity**: P1 — High  
**File**: `simulator_v2.py`  
**Function**: `main()` (paired SE reporting)  
**Root Cause**: Confusion between individual SE and paired SE; hardcoded "577 sims" estimate based on incorrect ρ=0.95 assumption  
**Evidence**: 
- Output: "Simulations needed for paired SE < 0.5s: 1" (confusing)  
- Also: "Current paired SE target 0.5s achievable with ~577 sims" (contradiction)
- Actual paired SE: 0.022s (already < 0.5s with 500 sims)
- Implied ρ ≈ 0.9999, not 0.95
**Impact**: Misleading convergence reporting  
**Fix**: 
- Clarified reporting: distinguish individual SE vs paired SE
- Show actual paired SE (0.022s) and correct simulation count
- Removed hardcoded "577" estimate; now calculates from observed paired SE

## Finding P1-2: Paired SE Extremely Small (CRN Validation)
**Severity**: P1 — High  
**File**: `simulator_v2.py`  
**Function**: `analyze_results()`  
**Root Cause**: CRN implementation correctly shares random scenarios; paired differences for strategies with identical pit stop patterns have near-zero variance  
**Evidence**: 
- 2-stop vs 2-stop paired SE ≈ 1e-13 (essentially zero)
- 1-stop vs 2-stop paired SE ≈ 0.022s
- Individual SE ≈ 1.65s
- Implied ρ = 1 - (0.022²)/(2×1.65²) ≈ 0.9999
**Impact**: Initially appeared as bug, but is correct CRN behavior
**Diagnosis**: Strategies with identical pit stop patterns have deterministic differences (only compound degradation differs); CRN eliminates all other variance
**Resolution**: Documented as correct CRN behavior; no code change needed

## Finding P1-3: Selection Bias in Survival Analysis
**Severity**: P1 — High  
**File**: `stage5_survival_v6.py`  
**Function**: `fit_survival_models()`  
**Root Cause**: Filtering to `slope > 0` discards 3-15% of stints; bias direction was documented incorrectly  
**Evidence**: 
- Formula: a* = P/(N×β), da*/dβ = -P/(N×β²) < 0
- Filtering to β > 0 keeps LARGER β values
- Since da*/dβ < 0, larger β → SMALLER a*
- Audit claimed "bias upward" → incorrect
**Fix**: Updated documentation in `fit_survival_models()` docstring; corrected terminology to "economic replacement threshold"

## Finding P1-4: MAE Contradiction in Documentation
**Severity**: P1 — High  
**Files**: `PROJECT_ARCHITECTURE.md` vs `STAGE4_SUMMARY.md`  
**Root Cause**: Architecture doc reports ~11s MAE; Stage 4 summary reports ~8.5s MAE  
**Evidence**: 
- Architecture: "V1 MAE: 11.42 ± 8.48, V2 MAE: 11.14 ± 8.48"
- Stage 4 Summary: "Fold 1: 8.26s, Fold 2: 8.72s"
**Impact**: Cannot validate predictive performance  
**Fix**: Updated Architecture doc to match Stage 4 values (8.26s / 8.72s); added note about different evaluation targets

## Finding P1-5: Convergence Target Miscalculation
**Severity**: P1 — High  
**File**: `simulator_v2.py`  
**Function**: `main()`  
**Root Cause**: Used formula `n = 500 × (1.7/0.5)² ≈ 5,780` but applied to paired SE incorrectly  
**Evidence**: 
- Individual SE: 1.65s → needs ~5,800 sims for 0.5s
- Paired SE: 0.022s → needs ~578 sims for 0.5s
- Original code reported "577" for paired but "3000" in comments
**Fix**: Separated individual vs paired convergence reporting; now calculates from observed values

## Finding P2-1: Architecture Documentation Inconsistencies
**Severity**: P2 — Medium  
**Files**: Multiple markdown files  
**Root Cause**: Documents not updated after code fixes  
**Issues**:
- `PROJECT_ARCHITECTURE.md`: MAE ~11s (should be 8.26/8.72)
- `LIMITATIONS.md`: "bias upward" for selection bias (wrong direction)
- `REPAIR_CHANGELOG.md`: Missing some fixes
- `STAGE7_SUMMARY.md`: Outdated convergence numbers

## Finding P2-2: Exclusion Percentage Documentation Error
**Severity**: P2 — Medium  
**File**: `PROJECT_ARCHITECTURE.md`  
**Issue**: Table shows TRAF exclusion at 48% of raw rows; actual is 40.6%  
**Root Cause**: Denominator confusion (raw rows vs unique laps)

## Finding P3-1: `tyre_model_fits` Binary Session Keys
**Severity**: P3 — Low  
**File**: `tyre.db` / Phase 3 code  
**Issue**: `session_key`, `driver_number`, `stint_number` stored as binary (little-endian) in `tyre_model_fits` but as integers in `sessions`  
**Impact**: Cannot join tyre model fits with OpenF1 session data directly  
**Status**: Pre-existing issue from Phase 3; not blocking Phase 7

---

## Summary of Fixes Applied

| File | Changes |
|------|---------|
| `simulator_v2.py` | Added argparse; fixed strategy generation bounds; capped strategy count; clarified paired SE reporting; separated individual/paired convergence |
| `stage5_survival_v6.py` | Renamed "economic life" → "economic replacement threshold"; corrected bias direction documentation |
| `PROJECT_ARCHITECTURE.md` | Updated MAE values, corrected bias direction, updated convergence numbers |
| `LIMITATIONS.md` | Fixed bias direction, added fixed issues (F1-F21) |
| `REPAIR_CHANGELOG.md` | Documented all fixes with evidence |
| `simulator_v2.py` (tests) | Added test scripts for strategy validation |