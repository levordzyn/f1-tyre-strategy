# F1 Tyre Degradation & Race Strategy

[![CI](https://github.com/levordzyn/f1-tyre-strategy/actions/workflows/ci.yml/badge.svg)](https://github.com/levordzyn/f1-tyre-strategy/actions/workflows/ci.yml)

An auditable Formula 1 data project: ingest race data, clean laps, estimate tyre
degradation, and compare pit strategies with a Monte Carlo simulator.

The project prioritises **correctness over impressiveness**: every number in the
database is traceable to a source, missing source data stays missing, and claims
are documented with their limitations.

## Repository layout

```text
.
├── f1_strategy/
│   ├── paths.py                 # project-relative paths (no absolute paths)
│   ├── ingestion/               # OpenF1, FastF1, and f1.db ingestion
│   ├── cleaning/                # lap cleaning and exclusion rules
│   ├── modeling/                # degradation, mixed-effects, survival models
│   ├── simulation/              # pit/SC models, Monte Carlo, backtests
│   └── audits/                  # project audit and data-quality checks
├── tests/                       # smoke test and FastF1 access probe
├── docs/                        # architecture, reports, limitations
├── .github/workflows/           # CI: install, compile, import, audit
├── data/                        # generated databases (ignored by Git)
├── cache/                       # API/FastF1 cache (ignored by Git)
├── logs/                        # ingestion logs (ignored by Git)
├── pyproject.toml
├── requirements.txt
└── README.md
```

The local-only `_local_archive/` directory contains development scripts and
internal notes. It is ignored by Git and is not part of the public project.

## Data sources

| Source | Role | Stored in |
|--------|------|-----------|
| OpenF1 API | Primary lap/stint/race-control data | `data/tyre.db` raw tables |
| FastF1 | Supplementary timing and high-frequency telemetry | `data/tyre.db` `fastf1_*` tables |
| `f1.db` | Optional read-only historical reference | `data/f1.db`, local only |

FastF1 sessions use deterministic keys (`year * 1000 + round`, for example
`2024001`). Re-running an ingestion is idempotent and does not duplicate rows.

## Current coverage

- FastF1 race sessions: **70** (2023: 22, 2024: 24, 2025: 24)
- FastF1 laps: **77,713**
- FastF1 stints: **3,943**
- FastF1 telemetry: **10,625,559** points
  (2023: 3,309,924; 2024: 3,865,545; 2025: 3,450,090)
- FastF1 per-lap telemetry stats: **3,057** rows
- OpenF1 raw tables: meetings, sessions, laps, stints, pit stops, race events,
  weather, intervals, positions, and drivers

The database is generated locally and ignored by Git. Rebuild it with the
ingestion commands below.

## Setup

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
# optional, enables the package from any working directory:
pip install -e .
```

Create `credentials.env` in the project root (never commit it):

```text
F1_USERNAME=your_f1tv_username
F1_PASSWORD=your_f1tv_password
```

FastF1 credentials are optional for public data but are used for authenticated
access when available. `credentials.env` and `.env` are excluded by
`.gitignore`.

## Common commands

Run from the repository root:

```powershell
# Check database integrity, keys, metadata, and orphans
python -m f1_strategy.ingestion.fetch_fastf1 --check

# Ingest one season with laps/stints only
python -m f1_strategy.ingestion.fetch_fastf1 --year 2024 --update --laps-only

# Ingest one season with high-frequency telemetry
python -m f1_strategy.ingestion.fetch_fastf1 --year 2024 --update --full-telemetry --max-laps-per-driver 10

# Repair selected rounds
python -m f1_strategy.ingestion.fetch_fastf1 --year 2024 --rounds 1,2,3,4 --force --laps-only

# Run verification
python -m tests.smoke_test_fastf1
python -m f1_strategy.audits.audit_project
```

`--update` skips completed sessions, but when `--full-telemetry` is requested a
session without telemetry is re-fetched. `--laps-only` refreshes laps and stints
without downloading telemetry.

## Pipeline modules

| Module | Purpose |
|--------|---------|
| `f1_strategy.ingestion.fetch_fastf1` | FastF1 ingestion, repair, metadata, telemetry, DB checks |
| `f1_strategy.ingestion.fetch_openf1` | OpenF1 raw ingestion |
| `f1_strategy.ingestion.fetch_f1db_to_tyre` | Copy reference `f1.db` tables into `tyre.db` |
| `f1_strategy.cleaning.clean_laps` | Lap cleaning and exclusion rules |
| `f1_strategy.modeling.tyre_model_baseline` | Per-stint baseline fits |
| `f1_strategy.modeling.stage4_mixed_effects` | Mixed-effects and walk-forward validation |
| `f1_strategy.modeling.stage5_survival` | Censoring-aware tyre-life estimates |
| `f1_strategy.modeling.phase3_rebuild` | Rebuild model tables with validation |
| `f1_strategy.simulation.pit_sc_model` | Pit-loss and safety-car models |
| `f1_strategy.simulation.simulator` | Monte Carlo race-strategy simulator |
| `f1_strategy.simulation.phase8_backtest` | Walk-forward strategy backtest |
| `f1_strategy.simulation.phase8_sensitivity` | Sensitivity analysis |
| `f1_strategy.audits.audit_project` | Syntax, credential, and database audit |
| `f1_strategy.audits.audit_data_quality` | Data-quality checks |
| `tests.smoke_test_fastf1` | Isolated end-to-end FastF1 smoke test |
| `tests.test_fastf1_access` | FastF1 credential and cache probe |

## Verification status

- `fetch_fastf1 --check`: integrity, quick check, foreign keys, orphans, and
  null telemetry checks pass.
- `tests.smoke_test_fastf1`: isolated DB, synthetic data, real cached session,
  idempotent saves, metadata, telemetry, and stale-log recovery pass.
- `f1_strategy.audits.audit_project`: 0 syntax errors, 0 bare `except`,
  0 hardcoded credentials, 0 database problems.

## Scope and limitations

- Dry-race tyre degradation only; wet/intermediate tyres are out of scope.
- Lap-time model uses fuel and track-evolution corrections; it does not model
  fuel loads, tyre temperatures, or engine modes directly.
- The simulator is single-car Monte Carlo decision support, not a full 20-car
  race replay.
- Some FastF1 source sessions have missing compound, tyre-life, or lap-time
  fields (for example, Miami 2025). Those values remain `NULL` rather than
  being invented.
- 2026 is not modelled until a complete season of data is available.

See `docs/PROJECT_ARCHITECTURE.md` and `docs/LIMITATIONS.md` for the full
assumptions and validation protocol.

## License

Released under the [MIT License](LICENSE).
