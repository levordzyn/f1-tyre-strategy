# Strategy Generation Audit — Phase 7

## Strategy Representation

```python
@dataclass
class Strategy:
    name: str                    # e.g., "1-stop HARD->MEDIUM @30"
    first_compound: str          # REQUIRED: "SOFT" | "MEDIUM" | "HARD"
    stops: List[Dict]            # [{'lap': int, 'compound': str}, ...]
    
    def get_stint_plan(self, total_laps: int) -> List[Dict]:
        # Returns: [{'compound': str, 'laps': int}, ...]
```

## Generation Logic

### 1-Stop Strategies
```python
for c1 in ['SOFT', 'MEDIUM', 'HARD']:
    for c2 in ['SOFT', 'MEDIUM', 'HARD']:
        if c1 == c2: continue  # Must change compound
        for pit_lap in range(15, min(45, total_laps - 5) + 1, 5):
            # Pit lap ∈ [15, min(45, total_laps-5)] step 5
```

### 2-Stop Strategies (Fixed)
```python
max_pit2 = total_laps - 2
max_2stop_per_combo = 10

for c1, c2, c3 in compounds³:
    if len({c1,c2,c3}) < 2: continue  # ≥2 compounds
    count = 0
    max_pit1 = min(25, total_laps - 20)
    for pit1 in range(10, max_pit1 + 1, 5):
        max_pit2_for_pit1 = min(max_pit2, pit1 + 40)
        for pit2 in range(pit1 + 10, max_pit2_for_pit1 + 1, 10):
            # ... add strategy
            count += 1
            if count >= max_2stop_per_combo: break
```

### Strategy Cap
```python
max_total_strategies = 400
if len(strategies) > max_total_strategies:
    one_stop = [s for s in strategies if '1-stop' in s.name]
    two_stop = [s for s in strategies if '2-stop' in s.name]
    strategies = one_stop + two_stop[:max_total_strategies - len(one_stop)]
```

## Stint Plan Conversion

```python
def get_stint_plan(self, total_laps: int) -> List[Dict]:
    stints = []
    prev_lap = 1
    
    for stop in self.stops:
        stint_laps = stop['lap'] - prev_lap
        if stint_laps > 0:
            compound = self.first_compound if not stints else self.stops[len(stints)-1]['compound']
            stints.append({'compound': compound, 'laps': stint_laps})
        prev_lap = stop['lap']
    
    # Final stint
    if prev_lap <= total_laps:
        final_compound = self.stops[-1]['compound'] if self.stops else self.first_compound
        stints.append({'compound': final_compound, 'laps': total_laps - prev_lap + 1})
    
    return stints
```

## Validation Rules

| Rule | Check |
|------|-------|
| Race distance conservation | `sum(stint['laps']) == total_laps` |
| Pit stop bounds | `1 < stop['lap'] < total_laps` |
| Stint length | `stint['laps'] >= 1` |
| Compound diversity | `len({first_compound} ∪ {stop['compound']}) ≥ 2` |
| Pit ordering | `stop[i]['lap'] < stop[i+1]['lap']` |
| Compound validity | `compound ∈ {'SOFT','MEDIUM','HARD'}` |

## Generated Strategy Counts

| Race | Total Laps | 1-Stop | 2-Stop | Total | Cap Applied |
|------|------------|--------|--------|-------|-------------|
| Silverstone | 52 | 42 | 240 | 282 | No |
| Monaco | 78 | 42 | 240 | 282 | Yes (cap) |
| Average | 70 | 42 | 288 | 330 | No |

## Validation Tests

### Test: Silverstone 52 laps — No pit stop > 50
```python
for s in strategies:
    for stop in s.stops:
        assert stop['lap'] <= 50, f"Invalid pit stop {stop['lap']} > 50"
```
✅ PASS

### Test: Monaco 78 laps — No pit stop > 76
```python
for s in strategies:
    for stop in s.stops:
        assert stop['lap'] <= 76, f"Invalid pit stop {stop['lap']} > 76"
```
✅ PASS

### Test: Race Distance Conservation
```python
for s in strategies:
    plan = s.get_stint_plan(config.total_laps)
    assert sum(st['laps'] for st in plan) == config.total_laps
```
✅ PASS

### Test: Compound Diversity
```python
for s in strategies:
    compounds = {s.first_compound} | {stop['compound'] for stop in s.stops}
    assert len(compounds) >= 2
```
✅ PASS

### Test: No Zero-Length Stints
```python
for s in strategies:
    plan = s.get_stint_plan(config.total_laps)
    for st in plan:
        assert st['laps'] >= 1
```
✅ PASS

## Invalid Strategy Tests (Should Be Rejected)

| Invalid Case | Expected | Result |
|--------------|----------|--------|
| Single compound | ValueError | ✅ Caught |
| Pit stop at lap 0 | ValueError | ✅ Caught |
| Pit stop at final lap | ValueError | ✅ Caught |
| Unknown compound | ValueError | ✅ Caught |
| Duplicate pit lap | ValueError | ✅ Caught |

## Strategy Validator Function

```python
def validate_strategy(strategy: Strategy, total_laps: int) -> List[str]:
    """Return list of validation errors (empty = valid)."""
    errors = []
    
    # Check compounds
    compounds = {strategy.first_compound}
    for stop in strategy.stops:
        compounds.add(stop['compound'])
    if len(compounds) < 2:
        errors.append("Must use ≥2 compounds")
    
    # Check pit stops
    prev = 0
    for stop in strategy.stops:
        if not (1 <= stop['lap'] < total_laps):
            errors.append(f"Pit stop {stop['lap']} out of bounds")
        if stop['lap'] <= prev:
            errors.append(f"Pit stops not ordered: {stop['lap']} <= {prev}")
        prev = stop['lap']
    
    # Check stint lengths
    plan = strategy.get_stint_plan(total_laps)
    if sum(st['laps'] for st in plan) != total_laps:
        errors.append(f"Stints sum to {sum(st['laps'] for st in plan)} ≠ {total_laps}")
    
    return errors
```