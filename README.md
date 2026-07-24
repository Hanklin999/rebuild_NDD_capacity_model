# rebuild_NDD_capacity_model — v1.0

A GitHub-ready decision-science rebuild of a real-world e-commerce Next-Day Delivery planning framework.

The original operating model was a rule-based Google Sheets tool used to connect platform demand, seller behavior, sorting limits, dock availability, routes, and NDD restrictions. This repository reconstructs the planning problem with **Python, forecasting, mixed-integer optimization, uncertainty simulation, and Streamlit** using fully synthetic data.

> Portfolio disclaimer: all data, costs, capacities, and operational rules in this repository are reconstructed, anonymized, or synthetic. No confidential company data is included.

## Decision flow

```mermaid
flowchart LR
    A[Synthetic SPX demand] --> B[Hybrid demand forecast]
    B --> C[Seller drop-off mapping]
    C --> D[Capacity optimization]
    D --> E[Monte Carlo and batch-event simulation]
    E --> F[Streamlit decision support]
```

## What v1.0 answers

- How much potential NDD demand should be accepted by region?
- Should the platform move NDD to the second shipping-option rank?
- How many routes are needed for each region?
- Should North or South SOC use up to two overtime hours?
- What is the cost/customer-impact trade-off?
- How often does the plan breach capacity under demand and throughput uncertainty?

## Core assumptions

- Normal SPX demand: 800K orders/day, including 200K potential NDD orders.
- Spike demand: 1.2M-3.0M SPX orders/day with 10% NDD share.
- North SOC capacity: 140K/day; South SOC: 50K/day.
- Route capacity: 1,408 parcels and 17-18 stores.
- Global ranking action cuts post-10:00 NDD demand by 30%.
- Two overtime hours maximum per SOC/day.
- Mid-mile, SLA, and free-shipping-threshold optimization are deliberately excluded.

See [`docs/assumptions.md`](docs/assumptions.md) and [`docs/mathematical_formulation.md`](docs/mathematical_formulation.md).

## Repository structure

```text
rebuild_NDD_capacity_model/
├── app.py
├── config/default.json
├── docs/
├── outputs/sample/
├── scripts/run_pipeline.py
├── src/rebuild_ndd_capacity_model/
│   ├── data_generator.py
│   ├── forecasting.py
│   ├── optimization.py
│   ├── simulation.py
│   └── pipeline.py
└── tests/
```

## Quick start

### Windows PowerShell

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python scripts/run_pipeline.py --strategy balanced
streamlit run app.py
```

### macOS/Linux

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python scripts/run_pipeline.py --strategy balanced
streamlit run app.py
```

The optimizer uses **Google OR-Tools/CBC** when installed. A SciPy MILP fallback is included for reproducible local testing.

## CLI examples

```bash
# Balanced plan, 14-day horizon, 200 simulations
python scripts/run_pipeline.py \
  --strategy balanced \
  --forecast-days 14 \
  --simulation-runs 200

# Customer-impact-first plan
python scripts/run_pipeline.py --strategy lowest_customer_impact

# Force OR-Tools
python scripts/run_pipeline.py --solver ortools
```

Outputs are written to `outputs/latest/`:

- `forecast_daily.csv`
- `forecast_by_region.csv`
- `order_plan.csv`
- `operations_plan.csv`
- `simulation_runs.csv`
- `summary.json`

## Forecasting design

v1.0 compares:

- 7-day seasonal naive forecast.
- `HistGradientBoostingRegressor` with calendar features.

It selects the lower-MAE method on a holdout window. Fixed spike dates use a business-event override because event magnitude is a planning scenario rather than a normal calendar pattern.

## Optimization design

The mixed-integer model decides:

- Accepted NDD orders by date and region.
- Global ranking action by weekday.
- SOC overtime hours.
- Regional route counts.

It enforces processing, route, store-coverage, and dock limits. The three strategies apply different weights to operating cost, ranking impact, and direct NDD restriction.

## Simulation design

Monte Carlo validation perturbs:

- Normal and spike demand.
- SOC processing capacity.
- Route parcel capacity.
- Hourly arrival shape.

A simplified batch-event queue estimates end-of-window backlog and breach probabilities.

## Tests

```bash
pytest -q
```

## Resume-ready description

> Rebuilt a nationwide next-day-delivery planning framework as a Python decision-science pipeline, integrating demand forecasting, mixed-integer capacity optimization, and Monte Carlo validation across two fulfillment centers and six geographic clusters; quantified trade-offs among NDD availability, route cost, and overtime under synthetic demand uncertainty.

## v1.1 candidates

- Add public-holiday calendar inputs.
- Optimize an explicit 09:00-18:00 ranking activation hour.
- Replace regional route counts with a vehicle-routing subproblem.
- Add model monitoring and forecast backtesting reports.
- Add an LLM explanation layer for planner-facing recommendations.
