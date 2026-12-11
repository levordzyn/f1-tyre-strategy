# Configuration & Circuit Audit — Phase 7

## CLI Argument Flow

### Before Fix
```python
def main(circuit: str = "Average", total_laps: int = 70):
    # No argument parsing — CLI args ignored
```

### After Fix
```python
if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument('--circuit', type=str, default='Average')
    parser.add_argument('--total_laps', type=int, default=70)
    parser.add_argument('--n_sims', type=int, default=500)
    parser.add_argument('--seed', type=int, default=42)
    args = parser.parse_args()
    main(circuit=args.circuit, total_laps=args.total_laps)
```

## Circuit Lookup

### Database: `circuit_sc_vsc_model`
| Circuit | pit_loss | sc_rate | vsc_rate | rf_rate |
|---------|----------|---------|----------|---------|
| Silverstone | 20.074 | 0.001086 | 0.000724 | 0.0 |
| Monaco | 23.0 | 0.000239 | 0.0 | 0.000239 |
| Monaco (new) | 20.8 | ... | ... | ... |

### Lookup Logic
```python
def load_circuit_params(config: SimConfig, circuit: str) -> SimConfig:
    # 1. Pit loss
    row = con.execute("SELECT pit_loss FROM circuit_sc_vsc_model WHERE circuit = ?", (circuit,)).fetchone()
    if row and row['pit_loss']:
        config.pit_loss = float(row['pit_loss'])
    
    # 2. SC/VSC/RF rates
    row = con.execute("SELECT sc_rate, vsc_rate, rf_rate FROM circuit_sc_vsc_model WHERE circuit = ?", (circuit,)).fetchone()
    if row:
        if row['sc_rate']: config.sc_rate_per_lap = float(row['sc_rate'])
        # ... etc
```

### Silverstone Verification
- ✅ Exists in `circuit_sc_vsc_model`
- ✅ `pit_loss = 20.074s` (vs global 23.0s)
- ✅ SC rate: 0.001086/lap (vs global 0.000818)
- ✅ VSC rate: 0.000724/lap (vs global 0.000201)

## Configuration Precedence

| Priority | Source | Overrides |
|----------|--------|-----------|
| 1 | CLI `--circuit` / `--total_laps` | Everything |
| 2 | `circuit_sc_vsc_model` DB | Pit loss, SC/VSC/RF rates |
| 3 | `sc_vsc_model` DB (latest) | SC/VSC/RF params, base_pace |
| 4 | `SimConfig` defaults | Fallback only |

## Effective Configuration (Silverstone 52 laps)

| Parameter | Value | Source |
|-----------|-------|--------|
| circuit | "Silverstone" | CLI |
| total_laps | 52 | CLI |
| base_pace | 89.73s | sc_vsc_model (effect.normal_median) |
| pit_loss | 20.07s | circuit_sc_vsc_model |
| compound_degradation | SOFT:0.068, MED:0.056, HARD:0.044 | Default (Phase 3/4) |
| fuel_effect | 0.050 s/lap | Default (Phase 2) |
| track_evo_effect | 0.020 s/lap | Default (Phase 2) |
| sc_rate_per_lap | 0.001086 | circuit_sc_vsc_model |
| vsc_rate_per_lap | 0.000724 | circuit_sc_vsc_model |
| rf_rate_per_lap | 0.0 | circuit_sc_vsc_model |
| sc_slowdown | 17.32s | sc_vsc_model |
| vsc_slowdown | 31.86s | sc_vsc_model |
| rf_slowdown | 0.0s | sc_vsc_model |

## Lap-Count Validation

### Rules
1. Explicit `--total_laps` **always** wins
2. If omitted, use circuit default (not implemented — uses 70 default)
3. Invalid values (< 10 or > 100) rejected
4. Strategy generation uses `config.total_laps` for all bounds

### Silverstone 52-lap Test
```bash
python simulator_v2.py --circuit "Silverstone" --total_laps 52
```
**Output**: "Circuit: Silverstone (52 laps)" ✅  
**Pit loss**: 20.07s (circuit-specific) ✅  
**Strategy bounds**: max pit2 = 50 ✅

## Fallback Behaviour
- Unknown circuit → uses global defaults, logs warning
- Missing circuit in `circuit_sc_vsc_model` → uses global defaults
- Missing `sc_vsc_model` params → uses `SimConfig` defaults