# 08_PHASE6_PITLOSS_SC_VSC_RF_AUDIT.md

## 7.1 Pit Loss Definition

- Total pit stops in data: 2090
- API fields: pit_duration (total stationary time), lane_duration (pit lane travel), stop_duration (service time)
- Implementation uses pit_duration as primary measure

## 7.2 Pit Loss Model (pit_loss_model table)

| Circuit | Pit Loss Best (s) | SE (s) | Direct Median (s) | Delta Median (s) | Delta Count |
|---------|------------------|--------|------------------|------------------|-------------|
| Austin | 20.022500000000008 | 0.3030314156034777 | 24.3 | 20.022500000000008 | 58 |
| Baku | 20.766999999999996 | 4.312542278211372 | 20.6 | 20.766999999999996 | 21 |
| Catalunya | 21.959000000000003 | 1.39276901500073 | 22.283 | 21.959000000000003 | 138 |
| Hungaroring | 20.019999999999982 | 0.22566161143019645 | 21.8 | 20.019999999999982 | 75 |
| Imola | 29.04400000000001 | 3.030648835376686 | 30.2 | 29.04400000000001 | 61 |
| Interlagos | 21.988 | 2.365613480785221 | 23.9 | 21.988 | 47 |
| Jeddah | 20.945999999999998 | 8.740072167542959 | 21.5165 | 20.945999999999998 | 33 |
| Las Vegas | 21.846000000000004 | 3.0492751174666886 | 21.511 | 21.846000000000004 | 64 |
| Lusail | 26.75399999999999 | 3.564970611766819 | 28.7 | 26.75399999999999 | 77 |
| Melbourne | 22.727999999999994 | 3.2804354656258243 | 18.2 | 22.727999999999994 | 68 |
| Mexico City | 22.187000000000012 | 3.043750816982463 | 22.645000000000003 | 22.187000000000012 | 40 |
| Miami | 24.778999999999996 | 2.741995298415933 | 22.5235 | 24.778999999999996 | 59 |
| Monte Carlo | 20.793999999999983 | 2.2717262241741984 | 24.278 | 20.793999999999983 | 43 |
| Montreal | 31.784999999999997 | 2.223424944257302 | 23.7 | 31.784999999999997 | 98 |
| Monza | 24.655 | 0.44869988084134094 | 24.6 | 24.655 | 55 |
| Sakhir | 23.065999999999974 | 2.443828299676499 | 24.7955 | 23.065999999999974 | 83 |
| Shanghai | 22.55499999999998 | 3.158106976710282 | 22.7965 | 22.55499999999998 | 65 |
| Silverstone | 20.073999999999984 | 2.3726734704565886 | 29.1 | 20.073999999999984 | 98 |
| Singapore | 31.95399999999998 | 5.042085785516477 | 29.7 | 31.95399999999998 | 45 |
| Spa-Francorchamps | 16.831999999999994 | 0.2844936791988943 | 23.3 | 16.831999999999994 | 71 |
| Spielberg | 21.155000000000015 | 0.7061289320290776 | 21.8 | 21.155000000000015 | 126 |
| Suzuka | 20.997500000000002 | 1.895175275869407 | 23.5 | 20.997500000000002 | 88 |
| Yas Marina Circuit | 21.588000000000022 | 0.6338842376633452 | 22.0265 | 21.588000000000022 | 61 |
| Zandvoort | 22.039000000000016 | 1.5641182665179099 | 20.9 | 22.039000000000016 | 83 |

## 7.3 Direct vs Delta Estimator Comparison

| Circuit | Delta (s) | Direct (s) | Diff (s) | Rel Diff (%) |
|---------|-----------|------------|----------|--------------|
| Austin | 20.023 | 24.300 | -4.277 | -17.6 |
| Baku | 20.767 | 20.600 | 0.167 | 0.8 |
| Catalunya | 21.959 | 22.283 | -0.324 | -1.5 |
| Hungaroring | 20.020 | 21.800 | -1.780 | -8.2 |
| Imola | 29.044 | 30.200 | -1.156 | -3.8 |
| Interlagos | 21.988 | 23.900 | -1.912 | -8.0 |
| Jeddah | 20.946 | 21.517 | -0.571 | -2.7 |
| Las Vegas | 21.846 | 21.511 | 0.335 | 1.6 |
| Lusail | 26.754 | 28.700 | -1.946 | -6.8 |
| Melbourne | 22.728 | 18.200 | 4.528 | 24.9 |
| Mexico City | 22.187 | 22.645 | -0.458 | -2.0 |
| Miami | 24.779 | 22.523 | 2.255 | 10.0 |
| Monte Carlo | 20.794 | 24.278 | -3.484 | -14.4 |
| Montreal | 31.785 | 23.700 | 8.085 | 34.1 |
| Monza | 24.655 | 24.600 | 0.055 | 0.2 |
| Sakhir | 23.066 | 24.796 | -1.730 | -7.0 |
| Shanghai | 22.555 | 22.797 | -0.242 | -1.1 |
| Silverstone | 20.074 | 29.100 | -9.026 | -31.0 |
| Singapore | 31.954 | 29.700 | 2.254 | 7.6 |
| Spa-Francorchamps | 16.832 | 23.300 | -6.468 | -27.8 |
| Spielberg | 21.155 | 21.800 | -0.645 | -3.0 |
| Suzuka | 20.998 | 23.500 | -2.502 | -10.6 |
| Yas Marina Circuit | 21.588 | 22.026 | -0.438 | -2.0 |
| Zandvoort | 22.039 | 20.900 | 1.139 | 5.4 |

**Finding**: Global medians close (22.35 vs 22.40s) but circuit-level differences exist. Methods estimate different quantities: delta = incremental net loss; direct = stationary time.

## 7.4 SC/VSC Effects on Lap Times

| Parameter | Value (s) |
|-----------|-----------|
| effect.sc_slowdown | 17.317999999999998 |
| effect.vsc_slowdown | 31.86399999999999 |
| effect.normal_median | 89.733 |

## 7.5 SC/VSC Periods (sc_periods table)

| Type | Count | Avg Duration (laps) |
|------|-------|---------------------|
| RF | 8 | 7.2 |
| SC | 57 | 7.0 |
| VSC | 14 | 2.2 |

## 7.6 Circuit-Specific Event Rates

| Circuit | SC Rate | VSC Rate | RF Rate | SC Count | VSC Count | RF Count | Total Laps |
|---------|---------|----------|---------|----------|-----------|----------|------------|
| Austin | 0.000353 | 0.000000 | 0.000000 | 1 | 0 | 0 | 2835 |
| Baku | 0.001335 | 0.000445 | 0.000000 | 3 | 1 | 0 | 2247 |
| Catalunya | 0.000261 | 0.000000 | 0.000000 | 1 | 0 | 0 | 3826 |
| Hungaroring | 0.000000 | 0.000000 | 0.000000 | 0 | 0 | 0 | 2611 |
| Imola | 0.000409 | 0.000000 | 0.000000 | 1 | 0 | 0 | 2446 |
| Interlagos | 0.000935 | 0.000000 | 0.000623 | 3 | 0 | 2 | 3208 |
| Jeddah | 0.001092 | 0.000000 | 0.000000 | 3 | 0 | 0 | 2746 |
| Las Vegas | 0.001059 | 0.000000 | 0.000000 | 2 | 0 | 0 | 1889 |
| Lusail | 0.002634 | 0.000000 | 0.000000 | 7 | 0 | 0 | 2658 |
| Melbourne | 0.002046 | 0.000682 | 0.000341 | 6 | 2 | 1 | 2932 |
| Mexico City | 0.000799 | 0.000400 | 0.000400 | 2 | 1 | 1 | 2502 |
| Miami | 0.001015 | 0.000507 | 0.000254 | 4 | 2 | 1 | 3942 |
| Monte Carlo | 0.000239 | 0.000000 | 0.000239 | 1 | 0 | 1 | 4178 |
| Montreal | 0.001015 | 0.000254 | 0.000000 | 4 | 1 | 0 | 3939 |
| Monza | 0.000000 | 0.000000 | 0.000000 | 0 | 0 | 0 | 1984 |
| Sakhir | 0.000603 | 0.000302 | 0.000000 | 2 | 1 | 0 | 3316 |
| Shanghai | 0.000700 | 0.000000 | 0.000000 | 2 | 0 | 0 | 2858 |
| Silverstone | 0.001086 | 0.000724 | 0.000000 | 3 | 2 | 0 | 2763 |
| Singapore | 0.000881 | 0.000441 | 0.000000 | 2 | 1 | 0 | 2270 |
| Spa-Francorchamps | 0.000533 | 0.000000 | 0.000000 | 1 | 0 | 0 | 1875 |
| Spielberg | 0.000828 | 0.000207 | 0.000000 | 4 | 1 | 0 | 4830 |
| Suzuka | 0.000701 | 0.000351 | 0.000351 | 2 | 1 | 1 | 2853 |
| Yas Marina Circuit | 0.000455 | 0.000000 | 0.000000 | 1 | 0 | 0 | 2196 |
| Zandvoort | 0.000722 | 0.000361 | 0.000361 | 2 | 1 | 1 | 2770 |

## 7.7 Red Flag Parameters

- rf_rate_per_lap: 0.00011482044952205988
- rf_count: 8.0
- rf_duration_params.shape: 0.43575772012552566
- rf_duration_params.scale: 16.6376857257091
- rf_duration_params.mean: 7.25
- rf_mean_duration: 7.25

## 7.8 Audit Conclusions

| Check | Status | Evidence |
|-------|--------|----------|
| Pit loss delta vs direct | **PARTIALLY CONSISTENT** | Global median close (22.35 vs 22.40s) but different quantities |
| SC slowdown measurement | **FROM RAW LAPS** | Not from clean_laps (excludes SC) |
| VSC slowdown | **HIGH (31.9s)** | Small sample (14 events), may include mixed conditions |
| RF slowdown | **0.0s** | Correct - race clock pauses |
| Circuit-specific rates | **AVAILABLE** | 24 circuits in circuit_sc_vsc_model |
| Zero-event circuits | **EXIST** | Several circuits with 0 SC/VSC |
| Delta vs direct equivalence | **NOT EQUIVALENT** | Different physical quantities |

**Overall Assessment**: Pit loss methodology sound but delta/direct equivalence overstated. VSC slowdown estimate likely inflated by small sample and confounding. RF handling correct (zero lap-time penalty). Circuit-specific parameters available.
