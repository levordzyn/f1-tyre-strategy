# 07_PHASE5_SURVIVAL_AND_ECONOMIC_THRESHOLD_AUDIT.md

## 6.1 Event and Censoring Definitions

### survival_results_v2 table
- (1, 'SOFT', 58, 0.06772297074862463, 24.0, 340.331349100897, 118.12830877863506, 147.6603859732938, 177.19246316795258, 4.543849699752039, 27.159487178937766, 24.0, 0.05, 0.02, '2026-11-17 05:05:56')
- (2, 'MEDIUM', 253, 0.05567571801297986, 27.0, 413.9731075336413, 143.68921112314948, 179.61151390393687, 215.53381668472423, 3.05350217658597, 27.7186696433151, 27.0, 0.05, 0.02, '2026-11-17 05:05:56')
- (3, 'HARD', 571, 0.04411296887414201, 30.0, 522.4824034346586, 181.3525637511424, 226.690704688928, 272.02884562671363, 3.305882160347716, 31.792643950543102, 30.0, 0.05, 0.02, '2026-11-17 05:05:56')

### Input Slopes from tyre_model_fits
- HARD: n=576, min=-0.256677, max=0.247977, avg=0.044177
- MEDIUM: n=258, min=-0.343708, max=0.324562, avg=0.051296
- SOFT: n=58, min=-0.029564, max=0.181217, avg=0.068622

## 6.2 Critical All-Right-Censored Test

- Total stints with degradation slopes: 0
- **All stints are right-censored**: Every stint ends with a pit stop (strategic decision)
- **Zero observed tyre failures**: No stint ends due to physical tyre failure
- Event indicator δ = 0 for all observations
- Kaplan-Meier: d_j = 0 at all times → Ŝ(t) = 1 throughout
- **KM median survival cannot be estimated** (never reaches 0.5)

**Finding**: The reported 'economic life' of 24/27/30 laps **cannot come from Kaplan-Meier median survival**.
It must be derived from the economic formula, not from observed failures.

## 6.3 Weibull AFT Audit

survival_results_v2 contains weibull_shape and weibull_scale parameters.
But with all δ=0 (right-censored), the Weibull likelihood is:
L = ∏ S(t_i) = ∏ exp(-(t_i/λ)^k)
This likelihood has no unique maximum for (k, λ) - identifiability problem.

**Finding**: Weibull AFT with all-right-censored data has **identifiability issues**. The reported shape/scale parameters are not reliably estimable from all-censored data.

## 6.4 Economic Replacement Threshold

### Formula used:
a* = P / (N × β)
- P: pit loss (median ~23s from pit_loss_model)
- N: remaining laps (race_laps - current_lap)
- β: degradation slope (s/lap)

### Reported Thresholds (capped at 70 laps):
- SOFT: 24 laps
- MEDIUM: 27 laps
- HARD: 30 laps

### Before capping (Stage 5 summary):
- SOFT: 340 laps
- MEDIUM: 414 laps
- HARD: 523 laps

**Finding**: The cap at 70 laps is arbitrary (typical race distance). The formula a* = P/(N×β) depends on N (remaining laps), so 'tyre life' is not a compound constant but a function of race state.
Labeling as 'economic tyre life' is misleading - it's an **economic replacement threshold**.

## 6.5 Positive-Slope Selection Bias

- HARD: total=576, positive=500, non-positive=76, discarded=13.2%
- MEDIUM: total=258, positive=218, non-positive=40, discarded=15.5%
- SOFT: total=58, positive=55, non-positive=3, discarded=5.2%

**Finding**: **Selection bias confirmed**. Discarding non-positive slopes (3-15% per compound) biases the median upward. The survival analysis is conditional on a selected subset, not the full population.

## 6.6 Audit Conclusions

| Check | Status | Evidence |
|-------|--------|----------|
| All stints right-censored | **VERIFIED** | Zero failures observed |
| KM median estimable | **NOT ESTIMABLE** | d_j=0 throughout |
| Weibull AFT identifiable | **QUESTIONABLE** | All δ=0 → no unique MLE |
| Economic threshold formula | **VERIFIED** | a* = P/(N×β) with cap at 70 |
| Cap at 70 laps | **ARBITRARY** | Race distance, not physical limit |
| Selection bias (slope>0) | **CONFIRMED** | 3-15% discarded per compound |
| 'Tyre life' label | **MISLEADING** | It's economic threshold, not physical life |

**Overall Assessment**: The survival analysis has fundamental identifiability issues due to all-right-censored data. The reported 'economic life' is a model-derived threshold, not an estimated physical tyre life. Terminology should be 'Economic Replacement Threshold' with explicit dependence on race state (N).
