# rebuild_NDD_capacity_model — v1.1

A configurable decision-science rebuild of an e-commerce Next-Day Delivery capacity-planning framework.

The original operating model connected platform demand, seller drop-off behavior, sorting limits, dock availability, routes, and NDD restrictions. This repository reconstructs the planning problem with **Python, forecasting, mixed-integer optimization, Monte Carlo validation, and Streamlit** using fully synthetic data.

> **Portfolio disclaimer:** all data, costs, capacities, and operational rules are reconstructed, anonymized, or synthetic. No confidential company data is included.

## Live decision flow

```mermaid
flowchart LR
    A[Configurable demand and calendar] --> B[Hybrid demand forecast]
    B --> C[Seller drop-off mapping]
    C --> D[OR-Tools capacity optimization]
    D --> E[Monte Carlo and batch-event simulation]
    E --> F[Streamlit decision support]
```

## What changed in v1.1

The Streamlit frontend now lets planners modify and rerun the model without editing JSON or Python:

- Spike-day list and recurring/additional free-shipping days.
- Normal and spike demand levels and NDD shares.
- Ranking-action timing and NDD reduction.
- Seller drop-off distributions.
- North/South SOC processing capacity, dock count, turns, overtime, truck count, and route limits.
- Boxes per truck, parcels per box, stores per route, and active-store rate.
- County/region categories, SOC mapping, and order-share percentages.
- Route, overtime, and service-restriction costs.
- Demand, processing, and route uncertainty parameters.
- Planning horizon, Monte Carlo runs, random seed, and strategy.

The app validates date formats, order-share totals, drop-off shares, and basic route feasibility before solving.

## Decisions and constraints

The mixed-integer model decides:

- Accepted NDD orders by date and county/region category.
- Global weekday ranking action.
- Overtime hours by SOC.
- Regional route counts.

It enforces:

- Processing capacity.
- Inbound and outbound dock slots.
- Truck availability and routes per truck.
- Configured maximum routes per day.
- Route parcel capacity.
- Minimum route coverage for active stores.

The effective SOC route limit is:

```text
min(
  inbound dock slots,
  outbound dock slots,
  available trucks × routes per truck per day,
  configured maximum routes per day
)
```

## Default scenario

- Normal SPX demand: 800K orders/day, including 200K potential NDD orders.
- Spike demand: 1.2M–3.0M SPX orders/day with 10% NDD share.
- North SOC capacity: 140K/day; South SOC: 50K/day.
- Default route capacity: 256 boxes × 5.5 parcels = 1,408 parcels.
- Global ranking action cuts eligible post-effective-hour NDD demand by 30%.
- Maximum two overtime hours per SOC/day.
- Mid-mile, SLA, and free-shipping-threshold optimization are excluded.

## Repository structure

```text
rebuild_NDD_capacity_model/
├── app.py
├── config/default.json
├── DEPLOYMENT.md
├── docs/
├── requirements.txt
├── scripts/
├── src/rebuild_ndd_capacity_model/
├── tests/
├── .github/workflows/tests.yml
└── .streamlit/config.toml
```

## Run locally on Windows

No PowerShell activation is required:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt -r requirements-dev.txt
.\.venv\Scripts\python.exe -m streamlit run app.py
```

Or double-click:

1. `scripts/setup_windows.bat`
2. `scripts/run_streamlit_windows.bat`

## Run tests

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

GitHub Actions runs the same tests on pushes and pull requests.

## Deploy

See [`DEPLOYMENT.md`](DEPLOYMENT.md) for the exact GitHub Desktop and Streamlit Community Cloud steps.

Community Cloud deployment coordinates:

```text
Repository: <your username>/rebuild-NDD-capacity-model
Branch: main
Main file path: app.py
Python: 3.12
```

## Output metrics

- Potential, accepted, and affected NDD orders.
- Affected-demand rate and equivalent NDD unavailability hours.
- SOC utilization, capacity buffer, overtime, and route plan.
- Route, overtime, and service-restriction costs.
- Processing and route breach probabilities.
- P95 ending backlog and maximum utilization.

## Resume-ready description

> Rebuilt a nationwide next-day-delivery planning framework as a configurable Python decision-science application, integrating demand forecasting, mixed-integer capacity optimization, and Monte Carlo validation across two fulfillment centers and editable geographic clusters; quantified trade-offs among NDD availability, truck and dock capacity, route cost, and overtime under synthetic demand uncertainty.
