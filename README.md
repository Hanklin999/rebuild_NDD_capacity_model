# NDD Capacity Decision Support — v1.1.1

[繁體中文 README](README_zh-TW.md) · [Deployment guide](DEPLOYMENT.md) · [Portfolio playbook（中文）](docs/PORTFOLIO_PLAYBOOK_zh-TW.md)

![Tests](https://github.com/Hanklin999/rebuild_NDD_capacity_model/actions/workflows/tests.yml/badge.svg)

A configurable decision-science rebuild of a real-world Next-Day Delivery (NDD) capacity-planning framework.

The application converts demand assumptions into a seven-day operating plan for:

- **N SOC / S SOC processing capacity**
- **Regional LH (line-haul / route) counts**
- **Overtime recommendations**
- **NDD ranking and restriction actions**
- **Capacity and route risk under uncertainty**

> **Portfolio disclaimer:** all data, costs, capacities, and operating rules are reconstructed, anonymized, or synthetic. No confidential company data is included.

## Live demo & screenshots

**[Launch the interactive Streamlit app](https://rebuild-ndd-capacity-model.streamlit.app/)**

The following screenshots show the planning workflow using a reconstructed sample scenario. All figures are illustrative, not actual company operating results.

### 1. Scenario configuration & weekly decision dashboard

Select a planning strategy, forecast horizon, and simulation count; review the weekly KPIs and daily recommended actions.

![Scenario configuration and weekly decision dashboard](demo/01ScenarioConfiguration.png)

### 2. Regional resource allocation

Review recommended LH counts, route capacity utilization, binding constraints, and expected actions by region and day.

![Regional LH planning and decision support](demo/02DecisionSupport.png)

### 3. Capacity analytics

Compare projected NDD demand, regional demand mix, SOC processing utilization, and regional LH counts over the planning horizon.

![Capacity and demand analytics](demo/03CapacityAnalytics.png)

### 4. Monte Carlo risk simulation

Assess the robustness of the capacity plan under demand and capacity uncertainty using stress-test results and risk metrics.

![Monte Carlo risk simulation](demo/04RiskSimulation.png)

## Why this project exists

The original operating model was a rule-based Google Sheets planning tool connecting platform demand, seller drop-off behavior, sorting limits, dock availability, routes, and NDD restrictions.

This repository rebuilds the same decision problem as a reproducible Python application:

```mermaid
flowchart LR
    A[Configurable demand & calendar] --> B[Hybrid demand forecast]
    B --> C[Seller drop-off mapping]
    C --> D[MILP capacity optimization]
    D --> E[Monte Carlo validation]
    E --> F[Streamlit decision support]
```

The goal is not to claim a production replacement. The goal is to demonstrate how operational knowledge can be translated into:

1. assumptions and data-generating rules,
2. decision variables,
3. hard constraints,
4. an objective function,
5. uncertainty validation,
6. and a planner-facing interface.

## What changed in v1.1.0

### More intuitive scenario controls

The Streamlit frontend is reorganized into four guided sections:

1. **Demand & calendar** — normal demand, spike dates, free-shipping days, NDD shares, ranking effects, and seller drop-off behavior.
2. **SOC, trucks & LH** — N/S SOC processing capacity, docks, inbound/outbound turns, trucks, route caps, overtime, boxes per truck, and parcels per box.
3. **Regional mix** — editable county/region categories, SOC mapping, order share, and implied store/demand preview.
4. **Costs & uncertainty** — route cost, overtime cost, restriction-cost proxy, and Monte Carlo variation assumptions.

Every major parameter includes a short Traditional Chinese explanation in the app.

### Seven-day action tables

The results page now provides three planner-friendly weekly tables:

#### 1. Daily action summary

- Potential NDD orders
- Accepted NDD orders
- Affected-demand rate
- Total LH count
- Overtime
- Risk level
- Expected actions

#### 2. N SOC / S SOC daily capacity plan

- Expected parcels vs. processing threshold
- Processing utilization and capacity buffer
- LH count vs. effective route limit
- Overtime
- Risk level
- Expected actions

#### 3. Regional LH plan

- Expected parcels vs. assigned LH capacity
- Recommended LH count
- Minimum LH count from store coverage
- Minimum LH count from parcel volume
- Binding route constraint
- Average parcels per route
- Risk level
- Expected actions

### New regional operational output

The pipeline now exports:

```text
regional_operations_plan.csv
```

This file exposes the optimizer's daily route recommendation by region rather than only the SOC-level total.

## Default planning scenario

- Normal SPX demand: **800K orders/day**
- Normal NDD share: **25%**
- Spike demand: **1.2M–3.0M orders/day**
- Spike NDD share: **10%**
- N SOC base capacity: **140K parcels/day**
- S SOC base capacity: **50K parcels/day**
- Route capacity: **256 boxes × 5.5 parcels = 1,408 parcels**
- Maximum overtime: **2 hours per SOC/day**
- Ranking action reduction: **30% of eligible post-effective-hour NDD demand**
- Route cost: **NT$8,000 per route**
- Overtime cost: **NT$100,000 per SOC-hour**
- Service-restriction cost proxy: **NT$30 per affected order**

## Decisions and constraints

The mixed-integer model decides:

- accepted NDD orders by date and region,
- whether to trigger a global weekday ranking action,
- overtime hours by SOC,
- regional LH / route counts.

It enforces:

- SOC processing capacity,
- inbound dock slots,
- outbound dock slots,
- truck availability,
- routes per truck,
- configured maximum route count,
- route parcel capacity,
- minimum route coverage for active stores.

The effective daily SOC route limit is:

```text
min(
  inbound dock slots,
  outbound dock slots,
  available trucks × routes per truck,
  configured maximum routes
)
```

## Forecasting and uncertainty

The forecasting layer compares:

- a 7-day seasonal-naive baseline,
- a histogram gradient-boosting model using calendar features.

Known spike dates are handled as scenario events rather than pretending a generic model can infer campaign magnitude from the calendar alone.

The Monte Carlo layer perturbs:

- normal and spike demand,
- SOC processing capacity,
- per-route capacity.

It reports breach probabilities, P95 ending backlog, and P95 maximum utilization.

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

## Run the CLI pipeline

```powershell
.\.venv\Scripts\python.exe scripts\run_pipeline.py `
  --strategy balanced `
  --forecast-days 7 `
  --simulation-runs 200 `
  --output outputs\sample
```

## Run tests

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

GitHub Actions runs the same test suite on pushes and pull requests.

## Repository structure

```text
rebuild_NDD_capacity_model/
├── app.py                         # Streamlit planner interface
├── config/default.json            # Default scenario
├── src/rebuild_ndd_capacity_model/
│   ├── data_generator.py          # Synthetic demand history
│   ├── forecasting.py             # Forecast baseline and ML model
│   ├── flow_mapping.py            # Order date → processing date
│   ├── optimization.py            # MILP decisions and constraints
│   ├── simulation.py              # Monte Carlo validation
│   ├── presentation.py            # Weekly risks and expected actions
│   └── pipeline.py                # End-to-end orchestration
├── demo/                           # Product screenshots
├── docs/
│   ├── assumptions.md
│   ├── mathematical_formulation.md
│   ├── USER_GUIDE_zh-TW.md
│   └── PORTFOLIO_PLAYBOOK_zh-TW.md
├── tests/
├── outputs/sample/
└── .github/workflows/tests.yml
```

## Model boundaries

This version intentionally excludes:

- mid-mile exchange modeling,
- SLA calculation,
- individual-store routing across 2,400 stores,
- free-shipping threshold optimization,
- real production data ingestion,
- automated execution of operational actions.

The expected-action text is a decision-support interpretation of the model output, not an automatic operational command.

## AI-assisted development disclosure

The implementation was developed with AI assistance. Project ownership lies in:

- selecting and defining the real operational problem,
- reconstructing business rules and assumptions,
- identifying decision variables and constraints,
- validating inconsistent assumptions,
- choosing scope boundaries,
- interpreting results and risks,
- designing the planner workflow and documentation.

This repository should be evaluated as an **AI-assisted decision-science reconstruction**, not as a claim that every line was written from memory without tooling.

## Resume-ready description

> Rebuilt a nationwide next-day-delivery planning framework as a configurable Python decision-support application, integrating calendar-based demand forecasting, mixed-integer capacity optimization, regional LH planning, and Monte Carlo validation across two SOCs and six geographic clusters.

For a more conservative wording:

> Led the problem formulation and AI-assisted development of a Python decision-support application that translated real fulfillment rules into configurable demand, SOC capacity, regional route, and uncertainty scenarios using synthetic data.

## Next steps

The most valuable next improvements are:

1. manually validate one complete day against a hand calculation,
2. add scenario-comparison views across the three strategies,
3. separate store share from order share,
4. add public-holiday processing rules,
5. document three sensitivity experiments with screenshots.

See [the Traditional Chinese portfolio playbook](docs/PORTFOLIO_PLAYBOOK_zh-TW.md) for a step-by-step plan.
