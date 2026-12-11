# 03_DATABASE_AND_DATA_INTEGRITY_AUDIT.md

## 2.1 Schema Summary

- **backtest_results**: 2,052 rows, 11 columns
- **baseline_models**: 5,161 rows, 12 columns
- **circuit_sc_vsc_model**: 24 rows, 15 columns
- **clean_laps**: 31,431 rows, 21 columns
- **drivers**: 1,436 rows, 11 columns
- **fetch_log**: 877 rows, 7 columns
- **intervals**: 1,467,500 rows, 7 columns
- **lap_exclusions**: 53,519 rows, 6 columns
- **laps**: 69,213 rows, 17 columns
- **meetings**: 74 rows, 11 columns
- **mixed_effects_final**: 0 rows, 11 columns
- **mixed_effects_results**: 1 rows, 4 columns
- **pit_loss_model**: 24 rows, 17 columns
- **pit_stops**: 2,090 rows, 9 columns
- **positions**: 30,960 rows, 6 columns
- **race_events**: 7,849 rows, 12 columns
- **sc_periods**: 79 rows, 11 columns
- **sc_vsc_model**: 21 rows, 4 columns
- **sensitivity_results**: 26 rows, 8 columns
- **sessions**: 304 rows, 10 columns
- **sim_results**: 20,000 rows, 5 columns
- **sim_summary**: 378 rows, 13 columns
- **sqlite_sequence**: 21 rows, 2 columns
- **stints**: 3,767 rows, 9 columns
- **survival_results**: 0 rows, 15 columns
- **survival_results_v2**: 3 rows, 15 columns
- **tyre_model_fits**: 892 rows, 16 columns
- **walkforward_results**: 0 rows, 9 columns
- **weather**: 10,434 rows, 11 columns

## 2.2 Raw Data Counts


## 2.3 Clean-Lap Arithmetic

- Raw laps (rows): 69,213
- Unique raw laps (session,driver,lap): 69,213
- Clean laps (rows): 31,431
- Unique clean laps: 31,431
- Exclusion rows: 53,519
- Unique excluded laps: 38,217
- Clean + Unique Excluded: 69,648
- Overlap (laps marked both clean and excluded): 435
- Unclassified raw laps: 0

**Interpretation**: Clean + Excluded = 69,648 vs Raw = 69,213. Difference: -435 laps. Overlap: 435. Multiple exclusion reasons per lap explain excess rows.

## 2.4 Exclusion Percentages

| Code | Count | % of Raw Rows | % of Unique Raw | % of Excluded |
|------|-------|---------------|-----------------|---------------|
| TRAF | 28,106 | 40.6% | 40.6% | 73.5% |
| OUTL | 10,651 | 15.4% | 15.4% | 27.9% |
| WET | 5,748 | 8.3% | 8.3% | 15.0% |
| SC | 3,045 | 4.4% | 4.4% | 8.0% |
| OUT | 2,329 | 3.4% | 3.4% | 6.1% |
| IN | 2,084 | 3.0% | 3.0% | 5.5% |
| L1 | 1,433 | 2.1% | 2.1% | 3.7% |
| VSC | 92 | 0.1% | 0.1% | 0.2% |
| RF | 16 | 0.0% | 0.0% | 0.0% |
| SHORT | 15 | 0.0% | 0.0% | 0.0% |

## 2.5 Stint Reconciliation

- Total stints: 3,767
- Duplicate stint keys: 0
- Stint boundary gaps: 1
- Tyre age at start range: (0, 54)
- Sample gaps:
  - Session 9693, Driver 30, Stint 5: gap laps 2-2
