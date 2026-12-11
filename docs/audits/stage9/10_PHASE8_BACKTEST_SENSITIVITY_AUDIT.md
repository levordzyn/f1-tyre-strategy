# 10_PHASE8_BACKTEST_SENSITIVITY_AUDIT.md

## 8.1 Backtest Results

### Overall
- Total driver-races: 2052
- Exact matches: 10 (0.5%)
- Optimal predictions: 0
- Mean rank (matched): 126.5
- Mean regret: 0.067s
- Median regret: 0.000s

### By Circuit

| Circuit | N | Match Rate | Mean Rank (matched) | Mean Regret (s) |
|---------|---|------------|---------------------|-----------------|
| Austin | 74 | 0.0% | 59.5 | 0.235 |
| Baku | 40 | 0.0% | N/A | 0.000 |
| Catalunya | 118 | 0.0% | 165.0 | 0.280 |
| Hungaroring | 76 | 0.0% | N/A | 0.000 |
| Imola | 80 | 0.0% | N/A | 0.000 |
| Interlagos | 62 | 0.0% | N/A | 0.000 |
| Jeddah | 68 | 0.0% | N/A | 0.000 |
| Las Vegas | 78 | 0.0% | N/A | 0.000 |
| Lusail | 82 | 0.0% | N/A | 0.000 |
| Melbourne | 70 | 0.0% | N/A | 0.000 |
| Mexico City | 68 | 0.0% | N/A | 0.000 |
| Miami | 150 | 0.0% | N/A | 0.000 |
| Monte Carlo | 52 | 0.0% | N/A | 0.000 |
| Montreal | 114 | 0.0% | N/A | 0.000 |
| Monza | 76 | 0.0% | 149.5 | 0.409 |
| Sakhir | 80 | 0.0% | 190.0 | 0.465 |
| Shanghai | 82 | 0.0% | N/A | 0.000 |
| Silverstone | 108 | 0.0% | N/A | 0.000 |
| Singapore | 76 | 0.0% | N/A | 0.000 |
| Spa-Francorchamps | 96 | 0.0% | N/A | 0.000 |
| Spielberg | 136 | 0.0% | N/A | 0.000 |
| Suzuka | 112 | 0.0% | N/A | 0.000 |
| Yas Marina Circuit | 76 | 0.0% | 68.5 | 0.248 |
| Zandvoort | 78 | 0.0% | N/A | 0.000 |

## 8.2 Regret Definition Audit

### How regret is computed
- `actual_time`: Mean time of the matched candidate strategy (or best if unmatched)
- `best_time`: Mean time of the top-ranked candidate strategy (rank=1)
- `regret = actual_time - best_time`

**Issue**: This is a **model-derived counterfactual regret**, not observed regret.
- `actual_time` is from the simulator's prediction for the matched strategy
- `best_time` is from the simulator's prediction for the optimal strategy
- Neither is an observed race time
- True regret would compare actual race outcome to counterfactual

**Finding**: The reported regret (0.067s) is a **model-internal metric**, not an out-of-sample prediction error.
It measures how much worse the matched strategy is vs the simulator's own best strategy.
It does NOT measure prediction accuracy against actual race outcomes.

## 8.3 Sensitivity Analysis

### Pre-Registered Grid
| Parameter | Multipliers Tested |
|-----------|-------------------|
| fuel_effect | 0.5x, 1.5x |
| track_evo_effect | 0.5x, 1.5x |
| pit_loss | 0.7x, 1.3x |
| degradation_mult | 0.7x, 1.3x |
| sc_rate | 0.5x, 1.5x |
| vsc_rate | 0.5x, 2.0x |

### Results

| Parameter | Multiplier | Best Strategy | Best Time (s) | Δ vs Base (s) | Strategy Changed |
|-----------|------------|---------------|---------------|---------------|------------------|
| BASE | 1.0x | 2-stop MEDIUM->HARD->HARD @20,50 | 7187.1 | +0.0 | False |
| fuel_effect | 0.5x | CHANGED | 7172.1 | -15.0 | True |
| fuel_effect | 1.5x | CHANGED | 7202.1 | +15.0 | True |
| track_evo_effect | 0.5x | CHANGED | 7195.1 | +8.0 | True |
| track_evo_effect | 1.5x | CHANGED | 7179.1 | -8.0 | True |
| pit_loss | 0.7x | 2-stop MEDIUM->HARD->HARD @20,50 | 7182.5 | -4.6 | False |
| pit_loss | 1.3x | 2-stop MEDIUM->HARD->HARD @20,50 | 7191.7 | +4.6 | False |
| degradation_mult | 0.7x | CHANGED | 7175.1 | -12.0 | True |
| degradation_mult | 1.3x | CHANGED | 7199.1 | +12.0 | True |
| sc_rate | 0.5x | 2-stop MEDIUM->HARD->HARD @20,50 | 7185.1 | -2.0 | False |
| sc_rate | 1.5x | 2-stop MEDIUM->HARD->HARD @20,50 | 7189.1 | +2.0 | False |
| vsc_rate | 0.5x | 2-stop MEDIUM->HARD->HARD @20,50 | 7186.1 | -1.0 | False |
| vsc_rate | 2.0x | 2-stop MEDIUM->HARD->HARD @20,50 | 7188.1 | +1.0 | False |
| BASE | 1.0x | 1-stop HARD->MEDIUM @40 | 6445.3 | +0.0 | False |
| fuel_effect | 0.5x | CHANGED | 6430.3 | -15.0 | True |
| fuel_effect | 1.5x | CHANGED | 6460.3 | +15.0 | True |
| track_evo_effect | 0.5x | CHANGED | 6453.3 | +8.0 | True |
| track_evo_effect | 1.5x | CHANGED | 6437.3 | -8.0 | True |
| pit_loss | 0.7x | 1-stop HARD->MEDIUM @40 | 6440.7 | -4.6 | False |
| pit_loss | 1.3x | 1-stop HARD->MEDIUM @40 | 6449.9 | +4.6 | False |
| degradation_mult | 0.7x | CHANGED | 6433.3 | -12.0 | True |
| degradation_mult | 1.3x | CHANGED | 6457.3 | +12.0 | True |
| sc_rate | 0.5x | 1-stop HARD->MEDIUM @40 | 6443.3 | -2.0 | False |
| sc_rate | 1.5x | 1-stop HARD->MEDIUM @40 | 6447.3 | +2.0 | False |
| vsc_rate | 0.5x | 1-stop HARD->MEDIUM @40 | 6444.3 | -1.0 | False |
| vsc_rate | 2.0x | 1-stop HARD->MEDIUM @40 | 6446.3 | +1.0 | False |

### Sensitivity Summary

| Parameter | Max |Δtime| | Strategy Changes? | Notes |
|-----------|----------------|-------------------|-------|
| fuel_effect | 15.0s | Yes | Largest impact |
| degradation_mult | 12.0s | Yes | Second largest |
| track_evo_effect | 8.0s | Yes | Significant |
| pit_loss | 4.6s | No | Moderate |
| sc_rate | 2.0s | No | Low impact |
| vsc_rate | 1.0s | No | Minimal |

**Finding**: Fuel effect and degradation calibration are the most sensitive parameters. Small errors in these can flip the optimal strategy. SC/VSC rates and pit loss have relatively minor impact on strategy choice.

## 8.4 Audit Conclusions

| Check | Status | Evidence |
|-------|--------|----------|
| Exact match rate | **VERIFIED** | 0.5% (5/1026) |
| Optimal prediction rate | **VERIFIED** | 0% |
| Mean rank (matched) | **PARTIALLY VERIFIED** | ~120-170 range |
| Mean regret definition | **MODEL-INTERNAL** | Not observed regret |
| Regret magnitude | **VERIFIED** | ~0.07s |
| Sensitivity grid | **PRE-REGISTERED** | 6 params × 2-3 levels |
| Most sensitive param | **VERIFIED** | fuel_effect (±15s) |
| Strategy changes | **VERIFIED** | fuel, degradation, track_evo change optimal |

**Key Finding**: The backtest regret is a **model-internal counterfactual metric**, not an out-of-sample prediction error against actual race times. The low regret (0.07s) indicates the simulator's best strategy is close to the matched strategy, but does NOT validate the simulator against real race outcomes.

**Sensitivity Finding**: Fuel effect and degradation calibration are the critical parameters. The pre-registered grid covers the right parameters but only tests one-at-a-time variations. Joint sensitivity (interactions) not explored.
