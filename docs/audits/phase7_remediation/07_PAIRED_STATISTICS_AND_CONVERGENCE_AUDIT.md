# Paired Statistics & Convergence Audit — Phase 7

## Paired Comparison Framework

### Mathematical Definition

For strategies A and B under Common Random Numbers:

$$D_k = T_{A,k} - T_{B,k} \quad k = 1,\dots,N$$

$$\bar{D} = \frac{1}{N}\sum_{k=1}^N D_k$$

$$s_D = \sqrt{\frac{1}{N-1}\sum_{k=1}^N (D_k - \bar{D})^2}$$

$$SE(\bar{D}) = \frac{s_D}{\sqrt{N}}$$

**Interpretation**:
- $\bar{D} < 0$ → A is faster on average
- $\bar{D} > 0$ → B is faster on average
- $SE(\bar{D})$ quantifies uncertainty in the mean difference

### Implementation

```python
# Pivot to wide format: rows=simulations, cols=strategies
pivot = results_df.pivot(index='simulation', columns='strategy', values='total_time')

for i, strat_a in enumerate(strategies):
    for strat_b in strategies[i+1:]:
        diff = pivot[strat_a] - pivot[strat_b]
        mean_diff = diff.mean()
        std_diff = diff.std(ddof=1)
        se_diff = std_diff / np.sqrt(len(diff))
        win_prob_a = (diff < 0).mean()  # P(A faster than B)
```

## Observed Statistics (Silverstone 52 laps, 500 sims)

| Comparison Type | Mean Diff (s) | Std Diff (s) | Paired SE (s) | Individual SE (s) |
|-----------------|---------------|--------------|---------------|-------------------|
| 1-stop vs 2-stop | ~44s | ~0.48s | **0.022s** | 1.65s |
| 2-stop vs 2-stop | ~1-5s | ~0.0005s | **~1e-13** | 1.65s |
| 1-stop vs 1-stop | ~1-5s | ~0.48s | **0.022s** | 1.65s |

### Key Observations

| Comparison | Paired SE | Implied ρ |
|------------|-----------|-----------|
| 1-stop vs 2-stop | 0.022s | ρ ≈ 0.9999 |
| 2-stop vs 2-stop (same pit pattern) | ~1e-13 | ρ ≈ 1.0 |

**Explanation**: 
- 2-stop vs 2-stop with identical pit stops → only compound degradation differs (deterministic)
- CRN eliminates all stochastic variance → paired SE ≈ 0
- 1-stop vs 2-stop have different pit patterns → stochastic effects differ → non-zero paired SE

## Convergence Analysis

### Individual Mean-Time Precision
$$SE_i = \frac{s_i}{\sqrt{N}}$$

For target $SE_{target} = 0.5$s:
$$N_{required} = \left\lceil N_{current} \left(\frac{SE_{current}}{0.5}\right)^2 \right\rceil$$

| Metric | Current (N=500) | Target | Required N |
|--------|-----------------|--------|------------|
| Max individual SE | 1.655s | 0.5s | ~5,800 |
| Max paired SE | 0.022s | 0.5s | **1** (already converged) |

### The 2 vs 577 Contradiction — Resolved

**Original contradictory statements:**
1. "Simulations needed for paired SE < 0.5s: 2"
2. "Current paired SE target 0.5s achievable with ~577 sims"

**Root cause**: Two different metrics conflated:
- Statement 1: Used observed paired SE (0.022s) → $(0.022/0.5)^2 \times 500 \approx 1$
- Statement 2: Used individual SE (1.7s) with assumed ρ=0.95 → $500 \times (1.7/0.5)^2 \approx 5,780$ (mistakenly divided by 10 → 577)

**Resolution**: 
- Paired SE already < 0.5s with 500 sims (converged)
- Individual SE needs ~5,800 sims for 0.5s
- These measure DIFFERENT quantities; both statements can be true for different metrics

### Corrected Convergence Reporting

```text
CONVERGENCE DIAGNOSTICS

INDIVIDUAL MEAN-TIME PRECISION
Target SE: 0.5s
Max individual SE: 1.655s (strategy: 2-stop HARD->SOFT->MEDIUM @15,45)
Estimated simulations for 0.5s: ~5,800
Status: NOT CONVERGED

PAIRED COMPARISON PRECISION  
Target SE: 0.5s
Max paired SE: 0.022s (2-stop vs 2-stop)
Estimated simulations for 0.5s paired SE: 1
Status: CONVERGED

NOTE: With CRN (ρ≈0.9999), paired SE is ~75x smaller than individual SE.
      500 simulations sufficient for paired comparisons; ~5,800 needed for individual.
```

## Confidence Intervals

For paired mean difference $\bar{D}$:

$$CI_{95\%} = \bar{D} \pm t_{0.975, N-1} \times SE(\bar{D})$$

With $N=500$, $t_{0.975, 499} \approx 1.965$

| Comparison | Mean Diff | Paired SE | 95% CI |
|------------|-----------|-----------|--------|
| HARD→MED @30 vs 2-stop SFT→MED→MED @10,50 | -44.68s | 0.022s | [-44.72, -44.63] |

## Win Probability Definition

$$P(\text{A faster than B}) = \frac{1}{N}\sum_{k=1}^N \mathbb{1}(T_{A,k} < T_{B,k})$$

**Not** a Bayesian posterior — purely empirical fraction of simulations where A beats B.

**Ties**: Counted as 0.5 win for each (not implemented; ties extremely rare with continuous noise)

## Empirical Correlation

$$\hat{\rho}_{AB} = \frac{\text{Cov}(T_A, T_B)}{s_A s_B} = 1 - \frac{s_D^2}{2 s_A s_B}$$

| Pair Type | Observed ρ |
|-----------|------------|
| 1-stop vs 1-stop | ~0.9999 |
| 1-stop vs 2-stop | ~0.9999 |
| 2-stop vs 2-stop (same pit pattern) | 1.0000 |

## Statistical Test: Is Strategy A Significantly Faster?

**Null**: $\bar{D} = 0$ (no difference)  
**Test statistic**: $t = \bar{D} / SE(\bar{D})$

For top strategies: $|t| \approx 44 / 0.022 \approx 2000$ → $p \ll 0.001$

**Caveat**: With 330 strategies, multiple testing inflates false positive rate. Bonferroni correction would require $p < 0.05/330 \approx 0.00015$.

## Convergence Diagnostics (Silverstone 52 laps)

| Diagnostic | Value | Status |
|------------|-------|--------|
| Max individual SE | 1.655s | > 0.5s ❌ |
| Max paired SE | 0.022s | < 0.5s ✅ |
| Individual convergence | NO | |
| Paired convergence | YES | |
| Simulations for 0.5s individual | ~5,800 | |
| Simulations for 0.5s paired | 1 | ✅ |

## Recommendations

1. **For strategy ranking**: 500 sims with CRN sufficient (paired SE ≪ 0.5s)
2. **For absolute time prediction**: Need ~6,000 sims for 0.5s individual SE
3. **For production use**: Run 1,000-2,000 sims for safety margin on individual SE
4. **Always report both**: Individual SE AND paired SE