# Phase 7 Simulator Audit & Remediation - Executive Summary

## Overall Status: CONDITIONAL PASS — DOCUMENTED LIMITATIONS

The Phase 7 single-car race strategy simulator has been audited and remediated. The core physics and Monte Carlo framework are mathematically sound, but several documentation and validation issues were identified and corrected.

## Confirmed Critical Fixes

| # | Issue | Status | Resolution |
|---|-------|--------|------------|
| 1 | Circuit/lap-count mismatch (Silverstone 52 laps) | ✅ FIXED | Added argparse; circuit & lap count now correctly resolved |
| 2 | Strategy generation exceeded race distance | ✅ FIXED | 2-stop pit stops now constrained by `total_laps` |
| 3 | Paired SE / simulation-count contradiction | ✅ CLARIFIED | Paired SE (0.022s) ≪ individual SE (1.65s); CRN works correctly |
| 4 | Strategy count explosion for long races | ✅ FIXED | Capped 2-stop strategies; max 400 total |
| 5 | Silverstone profile missing | ✅ VERIFIED | Silverstone exists in DB with pit_loss=20.1s |

## Key Technical Findings

1. **Track evolution sign**: Both correction (+γ) and simulator (-γ) are mathematically correct for their respective purposes
2. **Fuel model**: Both Phase 2 and Phase 7 use race-relative fuel (consistent)
3. **Paired SE**: CRN works correctly; paired SE (0.022s) ≪ individual SE (1.65s) due to ρ≈0.9999
4. **Selection bias in survival**: Filtering to slope>0 makes economic threshold SMALLER, not larger

## Validation Results

| Test | Result |
|------|--------|
| Silverstone 52 laps | ✅ PASS - Circuit resolved, 52 laps enforced |
| Monaco 78 laps | ✅ PASS - 2-stop strategies win (low pit loss) |
| Strategy validation | ✅ PASS - All strategies within race distance |
| Paired comparison | ✅ PASS - CRN working, paired SE = 0.022s |
| Idempotency | ✅ PASS - Re-runs add 0 rows |

## Remaining Limitations (P1/P2)

1. **Individual SE not converged** (1.65s > 0.5s target) — needs ~5,800 sims
2. **Architecture doc MAE values outdated** (8.26s vs 11.4s reported)
3. **Exclusion percentages** documented as 48% TRAF vs actual 40.6%
4. **Architecture MAE contradiction** (11s vs 8.5s) needs documentation alignment

## Recommendation

The simulator is **mathematically sound** for experimental strategy analysis. With the fixes applied, it correctly:
- Resolves circuits and lap counts from CLI
- Generates valid strategies within race distance
- Uses CRN for variance reduction
- Produces statistically valid paired comparisons

**Recommendation**: Proceed with Phase 8 (Backtest & Sensitivity) after addressing P1 documentation items.