# Strategy Ranking & Validation Audit — Phase 7

## Win Probability Definition

### Current Implementation
```python
wins = (results_df.groupby('simulation')['total_time'].transform('min') == results_df['total_time'])
results_df['is_win'] = wins

# Per strategy
strat_wins = results_df[(results_df['strategy'] == strategy) & (results_df['is_win'])].shape[0]
win_prob = strat_wins / n_sims
```

### Mathematical Definition
$$P_i = \frac{1}{N}\sum_{k=1}^N \mathbb{1}(T_{i,k} = \min_j T_{j,k})$$

### Properties
- $\sum_i P_i = 1$ (assuming no ties)
- Ties: not explicitly handled (extremely rare with continuous noise)
- Not a Bayesian posterior — purely frequentist

## Ranking Methodology

### Current Approach
1. Sort by `mean_time` (ascending)
2. Report `win_prob` as secondary metric
3. Top strategy = rank 1

### Selection Bias Issue
The strategy ranked #1 is selected **based on the same simulations** used to evaluate it. This introduces selection bias (winner's curse).

**Example**: With 330 strategies, the minimum of 330 noisy estimates is biased low.

### Mitigation (Not Yet Implemented)
Proper approach: Separate selection and evaluation
```python
# Selection set (e.g., 200 sims)
selection_df = run_monte_carlo(strategies, config_selection)
ranked = selection_df.groupby('strategy')['total_time'].mean().sort_values()
top_k = ranked.head(10).index.tolist()

# Evaluation set (independent, e.g., 300 sims)
eval_df = run_monte_carlo(top_k_strategies, config_eval)
# Report evaluation metrics
```

**Status**: Not yet implemented — documented as limitation

## Win Probability Interpretation

| win_prob | Interpretation |
|----------|----------------|
| 1.0 | Won every simulation (dominant) |
| 0.5 | Wins half the time (vs field) |
| 0.0 | Never won (but may be close) |

**Caveat**: `win_prob = 1.0` with 500 sims does NOT mean certainty. It means "did not lose in 500 trials." With paired SE = 0.022s, the true win probability could be < 1.0.

## Current Ranking (Silverstone 52 laps, 500 sims)

| Rank | Strategy | Mean Time | Std | Indiv SE | Win Prob |
|------|----------|-----------|-----|----------|----------|
| 1 | 1-stop HARD→MEDIUM @30 | 4767.58 | 36.998 | 1.655 | 1.000 |
| 2 | 1-stop MEDIUM→HARD @25 | 4767.65 | 36.998 | 1.655 | 0.000 |
| 3 | 1-stop MEDIUM→HARD @20 | 4768.31 | 36.998 | 1.655 | 0.000 |
| 4 | 1-stop HARD→MEDIUM @35 | 4768.74 | 36.998 | 1.655 | 0.000 |
| 5 | 1-stop HARD→MEDIUM @25 | 4768.92 | 36.998 | 1.655 | 0.000 |

**Observation**: Top 5 strategies within 1.3s (within 1 individual SE). Not statistically distinguishable at individual level, but paired SE = 0.022s shows clear separation.

## Paired Comparison of Top Candidates

| Comparison | Mean Diff | Paired SE | Win Prob (A) | 95% CI |
|------------|-----------|-----------|--------------|--------|
| HARD→MED @30 vs MED→HARD @25 | +0.07s | 0.022s | 0.5? | [-0.03, +0.17] |

**Note**: The top 2 strategies are NOT statistically distinguishable at paired level either (diff < 2×SE).

## Regret Metric

### Current Implementation
```python
# In backtest
regret = actual_time - best_time
# where actual_time = matched strategy mean time
#       best_time = min(mean_time) across all strategies
```

### Issues
1. **Model-internal counterfactual**: Compares simulator's prediction for actual strategy vs simulator's best predicted strategy — NOT against actual race outcome
2. **No observed race time**: Cannot compute true regret without actual race lap times
3. **Selection bias**: Best strategy in model ≠ best in reality

### Recommendation
Separate two metrics:
1. **Model-internal regret**: `model_actual - model_best` (current)
2. **True regret** (requires actual race data): `actual_race_time - model_best`

## Validation Requirements

### Minimum Requirements for Ranking Trust
- [x] All strategies satisfy race constraints
- [x] Paired comparisons for top 10
- [x] Convergence diagnostics reported
- [ ] Selection/evaluation separation
- [ ] Out-of-sample validation
- [ ] Sensitivity analysis on key parameters

## Current Limitations

| Limitation | Severity | Mitigation |
|------------|----------|------------|
| Selection bias in win_prob | High | Use separate eval set |
| win_prob=1.0 misinterpreted | Medium | Report as "0 losses in N trials" |
| No tie handling | Low | Ties rare with continuous noise |
| Single evaluation set | High | Implement selection/eval split |
| No out-of-sample test | High | Backtest against historical races |

## Validation Test Results

### Reproducibility Test
```bash
# Run 1
python simulator_v2.py --circuit Silverstone --total_laps 52 --seed 42
# Run 2 (same seed)
python simulator_v2.py --circuit Silverstone --total_laps 52 --seed 42
```
✅ Results identical (bitwise)

### Sensitivity Test
```bash
# Change seed
python simulator_v2.py --circuit Silverstone --total_laps 52 --seed 123
```
✅ Rankings change slightly (stochastic variation)

### Convergence Test
```bash
# Increase simulations
python simulator_v2.py --circuit Silverstone --total_laps 52 --n_sims 2000
```
✅ Individual SE decreases ~√4 = 2x (1.65 → ~0.83s)