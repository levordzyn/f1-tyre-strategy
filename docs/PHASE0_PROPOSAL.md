# Phase 0 Proposal: Operational Definitions, Pre-Registration & Phase 1 Plan

**Project:** F1 Tyre Degradation Predictor + Race Strategy Simulator
**Date:** 2026-11-16
**Status:** Awaiting your approval — do not proceed to modelling until confirmed.

---

## 1. Operational Definitions (Section 6 of Prompt)

Each definition includes: **definition**, **formula**, **parameters**, **why**, and **sensitivity plan**.

---

### 1.1 Clean Lap

**Definition:** A lap eligible for degradation modelling. All other laps are excluded with a reason code.

**Exclusion Rules & Reason Codes:**

| Code | Rule | Rationale |
|------|------|-----------|
| `L1` | Lap 1 (formation lap / race start) | Non-representative pace, cold tyres, traffic |
| `IN` | In-lap (pit entry, `pit_out` = False on next lap) | Slowed for pit entry, fuel delta |
| `OUT` | Out-lap (pit exit, `pit_out` = True) | Cold tyres, pit-lane speed limit, fuel delta |
| `SC` | Lap under Safety Car (any SC/VSC/red flag active) | Pace dictated by SC, not tyre |
| `VSC` | Lap under Virtual Safety Car | Delta-time enforced, not representative |
| `RF` | Red-flag lap (session stopped) | Non-racing conditions |
| `WET` | Wet/damp track (weather `track_condition` ≠ "Dry" OR compound = INTERMEDIATE/WET) | Different physics; model dry only in Phase A |
| `TRAF` | Traffic: interval to car ahead < `traffic_threshold` (default 1.5 s) for > 50% of lap (from `/intervals`) | Dirty air inflates lap time |
| `OUTL` | Outlier: corrected lap time > `median + k * MAD` (default `k=3`) within same stint | Measurement error / incident |
| `SHORT` | Lap time < `0.85 * session_median` (data error) | Telemetry glitch |

**Parameters (sensitivity grid):**
- `traffic_threshold`: [1.0, 1.5, 2.0] seconds
- `outlier_k`: [2.5, 3.0, 3.5]
- `short_factor`: [0.80, 0.85, 0.90]

**Why:** Transparent, reproducible exclusions. Every excluded lap logged with code for audit.

**Sensitivity Plan:** Re-run baseline models (Phase 3) across the full parameter grid; report how degradation slopes and intervals change. If conclusions flip, flag in `LIMITATIONS.md`.

---

### 1.2 Degradation

**Definition:** Pace loss per lap attributable to tyre ageing, **after correcting for fuel burn and track evolution**.

**Formula (per clean lap *i* in stint *s*):**

```
degraded_pace_i = corrected_lap_time_i - base_pace_s
```

Where:
- `corrected_lap_time_i = raw_lap_time_i - fuel_effect * fuel_laps_remaining_i - track_evo_effect * lap_number_i`
- `base_pace_s` = estimated stint-specific base pace (intercept of robust linear fit on corrected lap times vs. tyre age within stint)
- `fuel_effect` = seconds per lap of fuel burn (parameter, not fitted per stint)
- `track_evo_effect` = seconds per lap of track improvement (parameter, not fitted per stint)
- `fuel_laps_remaining_i` = laps remaining in stint at lap *i* (assuming constant fuel burn per lap)
- `lap_number_i` = absolute lap number in race (proxy for track evolution)

**Parameters (plausible ranges, sensitivity grid):**
- `fuel_effect`: [0.025, 0.035, 0.045] s/lap (≈ 1.0–1.8 kg/lap × 0.025–0.035 s/kg)
- `track_evo_effect`: [0.005, 0.015, 0.025] s/lap (literature range; varies by circuit)

**Why:** Fuel and track evolution are confounders. Making them **explicit parameters with ranges** (not hidden constants) forces honesty about uncertainty. We do not have per-lap fuel data; this is a proxy.

**Sensitivity Plan:** Every degradation estimate (per-stint slope, mixed-effects coefficients, survival hazards) is reported across the full 3×3 = 9 combinations of `(fuel_effect, track_evo_effect)`. Primary result uses midpoint (0.035, 0.015). If sign/magnitude of degradation flips across grid, report "not robust to fuel/track assumptions".

---

### 1.3 Predicted Lap Time

**Definition:** Lap time as a function of driver/car base pace, tyre age, compound, fuel, track evolution, with a **prediction interval**.

**Model Form (mixed-effects, Phase 4):**

```
lap_time_ijk = β_0
             + β_compound[compound_k] * tyre_age_ijk
             + β_fuel * fuel_laps_rem_ijk
             + β_track * lap_number_ijk
             + u_driver[j] + u_stint[k] + u_race[m]
             + ε_ijk
```

- `i` = lap, `j` = driver, `k` = stint, `m` = race
- Random effects: `u_driver ~ N(0, σ²_driver)`, `u_stint ~ N(0, σ²_stint)`, `u_race ~ N(0, σ²_race)`
- Residual `ε ~ N(0, σ²_resid)`
- **Prediction interval** for new lap: parametric (using fitted variance components) or bootstrap (preferred for small samples)

**Parameters:** Same `fuel_effect`, `track_evo_effect` as Degradation (shared sensitivity grid).

**Why:** Mixed-effects borrows strength across sparse stints; intervals propagate all uncertainty sources.

**Sensitivity Plan:**
- Vary `fuel_effect`, `track_evo_effect` across grid → report interval width and coverage changes
- Compare parametric vs. bootstrap intervals (bootstrap = 500 resamples of stints)
- Report coverage on held-out laps (in-stint forecast task, Section 7)

---

### 1.4 "Unacceptable" / Tyre Life

**Primary Definition (Economic):** The tyre age *a* at which the **expected marginal pace loss per additional lap** exceeds the **average pace gain per lap from a fresh set after paying the pit-stop time loss**.

```
Let:
  Δ_deg(a) = expected degradation slope at age a (s/lap) from model
  pit_loss = circuit-specific pit-stop time loss (s) (Phase 6)
  stint_remaining = expected laps to race end if no more stops
  fresh_pace_gain = (base_pace_on_fresh - base_pace_on_worn) / stint_remaining

Unacceptable age a* = min { a : Δ_deg(a) > fresh_pace_gain }
```

**Simplified Alternative (Fixed Threshold):** Tyre life = age where cumulative pace loss vs. fresh tyre exceeds `threshold` seconds (default 1.5 s/lap × stint length, or absolute 10 s total).

**Parameters (sensitivity grid):**
- `pit_loss`: circuit estimate ± 20% (from Phase 6 uncertainty)
- `fresh_pace_gain`: derived from model, varies by compound
- Fixed threshold: [8, 10, 12] seconds total pace loss

**Why:** Economic definition mirrors team decision logic (pit when tyre cost > pit cost). Fixed threshold is a transparent sanity check.

**Sensitivity Plan:** Report predicted tyre life under both definitions across all `(fuel_effect, track_evo_effect, pit_loss)` combinations. If recommended stint lengths differ by > 3 laps, flag as "strategy-sensitive to tyre-life definition".

---

### 1.5 Censoring

**Definition:** Stints end because teams **choose** to pit (strategy), not because tyres "failed". Observed stint length is **right-censored** tyre life.

**Handling:**
- **Event:** "Tyre end of life" = the lap where degradation slope exceeds economic threshold (Section 1.4) — a **latent** event we never directly observe.
- **Observed data:** For each stint, we see `(start_age, end_age, censored=True)` where `end_age` = laps completed before pit.
- **Model:** Parametric survival model (Weibull or log-normal) on latent tyre life, with right-censoring at observed `end_age`.
  - Hazard `h(a) = h_0(a) * exp(β_compound + β_driver + β_track + ...)`
  - Baseline hazard `h_0(a)` = Weibull(shape, scale) or piecewise constant
- **Estimation:** Maximum likelihood (or Bayesian with weak priors) using `lifelines` or `statsmodels` survival.
- **Prediction:** For a new stint at age `a`, compute `P(life > a + Δ | life > a)` = conditional survival probability.

**Why:** Standard survival analysis correctly uses censored data. Treating observed stint lengths as "true life" would bias estimates downward (teams pit early for strategy).

**Sensitivity Plan:**
- Compare parametric (Weibull) vs. non-parametric (Kaplan-Meier) survival curves
- Vary economic threshold (Section 1.4) → how does inferred hazard change?
- Report: "Censoring assumes teams pit optimally w.r.t. tyre life; if teams pit early for track position, hazard is overestimated."

---

### 1.6 Minimum Sample Sizes

**Rule:** Any estimate (slope, hazard, pit loss, SC rate) is **only reported** if its effective sample size meets the threshold. Otherwise: "insufficient data — not reported".

| Estimate Type | Minimum Requirement |
|---------------|---------------------|
| Per-stint linear slope | ≥ 5 clean laps in stint |
| Per-compound pooled slope (baseline) | ≥ 10 clean laps total across stints of that compound in training data |
| Mixed-effects variance component | ≥ 5 groups (drivers/stints/races) with ≥ 3 obs each |
| Pit loss per circuit | ≥ 5 clean pit stops in that circuit's history |
| SC/VSC rate per circuit | ≥ 3 race-control events in history |
| Survival model (per compound) | ≥ 20 stint-observations (censored or not) |
| In-stint forecast (horizon h) | ≥ 10 stints with ≥ h clean laps observed |

**Why:** Prevents overconfident claims from tiny samples. Enforced in code (raise warning, set estimate to `NaN` in output tables).

**Sensitivity Plan:** Report actual sample sizes alongside every estimate in tables. If a result is dropped due to minimum-N, note it explicitly.

---

## 2. Pre-Registration List

**Fixed before any results are seen.** Changes after seeing results are logged in `PRE_REGISTRATION_CHANGES.md` with (what, why, when).

### 2.1 Decisions Fixed Before Modelling
- All operational definitions above (Sections 1.1–1.6)
- Data-age variants V1/V2/V3 and recency weighting (below)
- Baseline models: (a) constant pace, (b) per-compound linear pooled, (c) recent-laps average
- Model sequence: per-stint robust linear → mixed-effects → survival
- Metrics: MAE, RMSE, interval coverage (80%), calibration plots
- Walk-forward scheme: train on earlier races only, test on next race
- Minimum sample sizes (Section 1.6)
- Sensitivity grids for `fuel_effect`, `track_evo_effect`, `traffic_threshold`, `outlier_k`, `pit_loss`, tyre-life threshold
- Random seeds: `numpy.random.seed(42)`, `random.seed(42)`, `PYTHONHASHSEED=42`
- Monte Carlo runs: determined by convergence check (Section 8.2 of prompt), minimum 2000
- Common random numbers across strategies in simulator

### 2.2 Data-Age Variants (Section 7)

| Variant | Training Data for Race *R* | Recency Weighting |
|---------|----------------------------|-------------------|
| **V1** | Current season only (races < R) + current weekend practice | None (equal weight) |
| **V2** | All seasons (2023–2025) races < R | None (equal weight) |
| **V3** | All seasons (2023–2025) races < R | Exponential: `weight = exp(-λ * days_since_race)` with `λ = ln(2) / 365` (half-life = 1 year) |

**Pre-registered comparison:** For each race *R* in 2024–2026 (walk-forward), fit each variant on data < *R*, predict degradation for *R*, compute paired error differences (V1–V2, V1–V3, V2–V3) with 95% CI via bootstrap (500 resamples of races). Report: "Does pooling history help/hurt? Is recency weighting better than equal weight?"

### 2.3 Metrics (Pre-Registered)

| Task | Metric | Target |
|------|--------|--------|
| In-stint forecast (horizon h) | MAE_h, RMSE_h | Beat baselines |
| In-stint forecast | 80% interval coverage | 0.75–0.85 (calibrated) |
| Pre-race forecast (per compound) | MAE vs. observed stint curves | Beat baselines |
| Tyre life estimate | Median absolute error vs. observed stint lengths | — (censored, interpret cautiously) |
| Permutation control | MAE with shuffled tyre age | Must be >> real MAE |
| Survival model | Log-likelihood, calibration plot | — |

### 2.4 Baselines (Always Reported)
1. **Constant pace:** `lap_time = median_clean_lap_time_stint`
2. **Per-compound linear pooled:** `lap_time = α_c + β_c * tyre_age` (fit on all training stints of compound *c*)
3. **Recent-laps average:** `lap_time = mean(last 3 clean laps in stint)`

---

## 3. Phase 1 Plan: Data Fetch & Verification

### 3.1 Inspect `f1.db` (Read-Only)
**Goal:** Identify tables/columns reusable for tyre project (race calendar, results, grid, qualifying, practice best laps, daily weather). **Never write to `f1.db`.**

**Action:** Run schema inspection script (below). Output → decide which tables to mirror/reference in `tyre.db`.

### 3.2 OpenF1 Endpoints for One Completed Race
**Target race:** 2024 Austrian Grand Prix (meeting_key=1227, session_key=9472 — **verify from `/meetings` and `/sessions`**).

**Endpoints & Filters (one sample request each):**

| Endpoint | Filters | Purpose |
|----------|---------|---------|
| `/meetings` | `year=2024` | Find meeting_key for Austria |
| `/sessions` | `meeting_key=1227, session_name=Race` | Get session_key for race |
| `/laps` | `session_key=9472` | All laps (driver, lap_number, lap_duration, sector times, pit_out, date_start) |
| `/stints` | `session_key=9472` | Compound, lap_start, lap_end, tyre_age_at_start |
| `/pit` | `session_key=9472` | Pit stop records (driver, lap_number, pit_duration, sector times) |
| `/race_control` | `session_key=9472` | Flags, SC/VSC/red flag messages with timestamps |
| `/weather` | `session_key=9472` | Track/air temp, humidity, wind, track_condition per timestamp |
| `/intervals` | `session_key=9472` | Gap to car ahead (~4s resolution) for traffic detection |
| `/position` | `session_key=9472` | Position per driver per lap (for backtest grid order) |
| `/drivers` | `session_key=9472` | Driver info (number, name, team) |

**Rate limiting:** Free tier — implement retry with exponential backoff on 429, cache every response locally (raw JSON in `cache/openf1/`), make fetching idempotent.

### 3.3 Code: One Sample Request Per Endpoint
**File:** `phase1_verify_openf1.py` (run once, print keys + 3 rows each, then stop).

```python
# phase1_verify_openf1.py
import os
import json
import time
import requests
from pathlib import Path

BASE = "https://api.openf1.org/v1"
CACHE_DIR = Path("cache/openf1")
CACHE_DIR.mkdir(parents=True, exist_ok=True)

SESSION_KEY = 9472  # 2024 Austrian GP Race — VERIFY FROM /sessions FIRST

def fetch(endpoint, params=None):
    url = f"{BASE}/{endpoint}"
    cache_file = CACHE_DIR / f"{endpoint.replace('/', '_')}_{json.dumps(params, sort_keys=True)}.json"
    if cache_file.exists():
        with open(cache_file) as f:
            return json.load(f)
    for attempt in range(5):
        r = requests.get(url, params=params, timeout=30)
        if r.status_code == 429:
            wait = 2 ** attempt
            print(f"  429, waiting {wait}s...")
            time.sleep(wait)
            continue
        r.raise_for_status()
        data = r.json()
        with open(cache_file, "w") as f:
            json.dump(data, f)
        return data
    raise RuntimeError("Too many 429s")

def sample(endpoint, params, label):
    print(f"\n=== {label} ===")
    data = fetch(endpoint, params)
    print(f"Rows: {len(data)}")
    if data:
        print("Keys:", list(data[0].keys()))
        for row in data[:3]:
            print(row)

if __name__ == "__main__":
    # 1. Meetings (find Austria 2024)
    sample("meetings", {"year": 2024}, "Meetings 2024")

    # 2. Sessions for Austria (meeting_key=1227 from above)
    sample("sessions", {"meeting_key": 1227}, "Sessions Austria 2024")

    # 3. Laps for race session
    sample("laps", {"session_key": SESSION_KEY}, "Laps")

    # 4. Stints
    sample("stints", {"session_key": SESSION_KEY}, "Stints")

    # 5. Pit stops
    sample("pit", {"session_key": SESSION_KEY}, "Pit stops")

    # 6. Race control
    sample("race_control", {"session_key": SESSION_KEY}, "Race control")

    # 7. Weather
    sample("weather", {"session_key": SESSION_KEY}, "Weather")

    # 8. Intervals
    sample("intervals", {"session_key": SESSION_KEY}, "Intervals")

    # 9. Position
    sample("position", {"session_key": SESSION_KEY}, "Position")

    # 10. Drivers
    sample("drivers", {"session_key": SESSION_KEY}, "Drivers")

    print("\n✅ Sample complete. Check keys above match prompt [VERIFY] items.")
```

**Run Command (PowerShell):**
```powershell
$env:PYTHONUTF8=1; python phase1_verify_openf1.py
```

**Expected Output:** For each endpoint — row count, list of keys, 3 sample rows. You paste this output; I verify field names match prompt assumptions (e.g., `/laps` has `lap_duration`, `pit_out`, `sector_1`/`sector_2`/`sector_3`; `/stints` has `compound`, `lap_start`, `lap_end`, `tyre_age_at_start`; `/pit` has `pit_duration` vs `sector` times).

**Most Likely Errors & Fixes:**
1. **`KeyError` on field name** → field names differ from prompt; we adjust parsing to actual keys.
2. **`requests.exceptions.SSLError` / timeout** → network/proxy; try `pip install --upgrade certifi` or increase timeout.
3. **Empty list for `/intervals` or `/race_control`** → session may not have data; try another race (e.g., 2024 British GP).

---

## 4. Next Steps (After Your Approval)

1. You run `phase1_verify_openf1.py` and paste output.
2. I confirm field names, adjust parsing code.
3. **Phase 1 full fetch script** → populate `tyre.db` with all completed races (2023–2026).
4. **Phase 2** — clean laps & events (apply exclusions, build SC/VSC periods).
5. **Phase 3** — baseline tyre models.
6. ...and so on per roadmap.

---

## 5. Your Confirmation Required

Please review:
- [ ] Operational definitions (1.1–1.6) — formulas, parameters, sensitivity grids
- [ ] Pre-registration list (2.1–2.4) — nothing missing?
- [ ] Phase 1 plan (3.1–3.3) — target race OK? Endpoints complete?

**Reply with approval** (or edits) and the output of `phase1_verify_openf1.py`. I will not write modelling code until you confirm.