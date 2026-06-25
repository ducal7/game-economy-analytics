# Game Economy Analytics

[![CI](https://github.com/ducal7/game-economy-analytics/actions/workflows/ci.yml/badge.svg)](https://github.com/ducal7/game-economy-analytics/actions/workflows/ci.yml) [![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE) [![Python](https://img.shields.io/badge/python-3.11%2B-blue.svg)](https://www.python.org/)


An end-to-end analytics warehouse and dashboard over a **synthetic free-to-play
game economy** — built to be cloned and run end-to-end with zero paid cloud.

A seeded generator emits raw event/transaction tables; **dbt-core on DuckDB**
transforms them through a `staging → marts` layer into cohort, funnel, retention,
DAU/MAU and economy-balance KPIs; a **Streamlit** dashboard and a set of committed
plots read those marts.

> **All data is synthetic** — produced by `src/economy/generate.py` from a fixed
> seed. No external datasets, no employer data, no credentials anywhere.

---

## Problem framing

Live-service games run on two intertwined loops:

1. **The player loop** — acquire → activate → retain → monetise. You need
   cohorts, funnels, retention curves and DAU/MAU to know whether the game is
   growing and sticky.
2. **The economy loop** — a soft currency that players *earn* (sources: login
   bonuses, quests, ads, purchases) and *spend* (sinks: upgrades, gacha, entry
   fees). If sources outpace sinks the currency inflates; if sinks dominate
   players churn. The "house" wants a controlled, slightly positive float —
   a **house-edge**-style balance.

This repo models both loops on synthetic data and surfaces the KPIs an analytics
team would actually monitor.

## Architecture

```
                    seeded synthetic generator  (python -m economy.generate)
                                 │
                                 ▼
        raw schema  ── users · sessions · purchases · currency_flows
                                 │
                    dbt staging (views)          models/staging/*.sql
        ── stg_users · stg_sessions · stg_purchases · stg_currency_flows
                                 │   (typed, signed-coins convention)
                                 ▼
                    dbt marts (tables)            models/marts/*.sql
   ┌─────────────────┬───────────────────┬──────────────┬───────────────────┐
   │ mart_retention  │ mart_signup_      │ mart_funnel  │ mart_dau_mau      │
   │ mart_retention_ │ cohorts           │              │ mart_economy_     │
   │ curve           │                   │              │ daily             │
   └─────────────────┴───────────────────┴──────────────┴───────────────────┘
                                 │
                 ┌───────────────┴────────────────┐
                 ▼                                 ▼
        Streamlit dashboard               committed PNG plots
        (streamlit_app.py)                (reports/*.png, make plots)
```

Everything lives in a single local **DuckDB** file (`data/economy.duckdb`):
raw tables in schema `raw`, models in schema `main`.

**Production analog.** In a real deployment this would be event streams landed in
**BigQuery** (warehouse) or **ClickHouse** (real-time analytics), the same dbt
models running on that warehouse, and **Metabase / Looker** for dashboards. Here
DuckDB + Streamlit reproduce the whole shape for free and offline.

## Layers & models

| Layer    | Model | Grain / purpose |
|----------|-------|-----------------|
| staging  | `stg_users`, `stg_sessions`, `stg_purchases`, `stg_currency_flows` | typed 1:1 cleans of raw events; adds signup cohort keys and a signed-coins convention |
| marts    | `mart_retention` | D1/D7/D30 retention per daily signup cohort |
| marts    | `mart_retention_curve` | pooled retention curve, day-offset 0–30 over *eligible* users |
| marts    | `mart_signup_cohorts` | weekly cohorts: size, payer conversion, revenue, ARPU/ARPPU |
| marts    | `mart_funnel` | signup → return → first purchase → repeat purchase |
| marts    | `mart_dau_mau` | DAU, trailing-30-day MAU, stickiness |
| marts    | `mart_economy_daily` | coins sourced vs sunk, net flow, circulating float, sink ratio / house edge |

### Data quality tests

dbt tests run as part of `dbt build`:

- **`not_null` / `unique`** on every primary key (`user_id`, `session_id`,
  `flow_id`, cohort/date grains).
- **`relationships`** from `stg_sessions`, `stg_purchases`, `stg_currency_flows`
  back to `stg_users`.
- **`accepted_values`** on `direction` and `acquisition_channel`.
- A custom **`between_bounds`** generic test asserting every rate/ratio
  (retention, conversion, stickiness) stays in `[0, 1]`.
- A **singular test** asserting purchase coins reconcile exactly between the
  `purchases` table and the `purchase` rows of the currency ledger.

## How to run

Requires Python 3.11.

```bash
# 1. Environment
python3.11 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"

# 2. Full pipeline: generate data → dbt build → render plots
make all

# 3. (optional) Interactive dashboard at http://localhost:8501
make dashboard

# Quality gates
make lint      # ruff check .
make test      # pytest
```

`make all` runs `make data` (writes `data/economy.duckdb`), `make build`
(`dbt build`), then `make plots` (writes `reports/*.png`). The `Makefile` exports
`DBT_PROFILES_DIR` to the repo root so the committed `profiles.yml` is used and
the DuckDB path stays relative — no global config, no secrets.

## Results

Generated from the default run (seed `7`, 2,500 users, 140 days). Plots are
committed under `reports/` so results are visible without launching Streamlit.

### Retention
Pooled retention curve with D1/D7/D30 annotated. D1 ≈ 36%, D7 ≈ 17%, decaying
toward a small long-tail by D30 — a realistic mobile-game shape.

![Retention curve](reports/retention_curve.png)

### Lifecycle funnel
Signup → returned (D1+) → first purchase → repeat purchase. ~86% of installs
return at least once; ~9% convert to a first purchase.

![Funnel](reports/funnel.png)

### DAU / MAU
Daily and trailing-30-day active users with stickiness (DAU/MAU) on the
secondary axis.

![DAU/MAU](reports/dau_mau.png)

### Economy balance
Daily coins sourced vs sunk, and the cumulative circulating float. Sinks
deliberately run **below** sources (~65% sink ratio), so the house retains a
controlled, growing float — the economy analog of a house edge.

![Economy balance](reports/economy_balance.png)

## Project layout

```
game-economy-analytics/
├── src/economy/          # seeded generator + plotting utilities (package `economy`)
├── models/staging/       # dbt staging views + sources/tests
├── models/marts/         # dbt marts (cohorts, funnel, retention, DAU/MAU, economy)
├── macros/               # custom generic test (between_bounds)
├── tests/                # pytest suite (generator, invariants, built marts) + dbt/ singular test
├── reports/              # committed result plots (PNG)
├── streamlit_app.py      # dashboard reading the marts
├── dbt_project.yml · profiles.yml
├── Makefile · pyproject.toml · .github/workflows/ci.yml
```

## CI

`.github/workflows/ci.yml` runs on Python 3.11: `ruff check` → generate data →
`dbt build` (against a local CI DuckDB) → `pytest`. `DBT_PROFILES_DIR` points at
the repo so the committed `profiles.yml` is used with a relative DuckDB path.

## License

MIT — see [LICENSE](LICENSE). © 2026 Aditya Singh Rathore.
