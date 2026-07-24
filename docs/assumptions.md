# Model assumptions — v1.1

All assumptions are editable in the Streamlit frontend and can be downloaded as scenario JSON.

## Demand and calendar

- Normal-day SPX orders default to 800,000 with a 25% NDD share.
- Spike-day SPX orders default to 1.2M–3.0M with a 10% NDD share.
- Spike days use an editable `MM-DD` list.
- Free-shipping days support editable recurring weekdays and additional `MM-DD` dates.
- Free-shipping multipliers do not stack on spike days.
- Friday 14:00–23:00 demand uses an editable same-hour multiplier.

## Seller drop-off

Default weekday distribution:

- 20% same-day evening
- 35% next-day daytime
- 45% close to deadline

Saturday and Sunday voluntary drop-off shares are separately configurable. The model maps orders into future processing days with a simplified flow kernel.

## Network

- Two SOCs are modeled: North and South.
- Mid-mile is excluded.
- Inbound and outbound dock windows are separate but both constrain daily routes.
- Truck availability, routes per truck, and maximum routes per day are explicit limits.
- Actual route count is decided by the optimizer.
- Route parcel capacity equals boxes per truck multiplied by parcels per box.
- Region order shares are also used to allocate store counts in v1.1.

## Stores

Default assumptions:

- 2,400 stores
- 700 parcel slots/store
- 300 daily pickups/store
- 1.75-day average pickup duration
- 95% active-store rate
- 17–18 stores per route

## Costs

- Route fixed cost
- SOC overtime cost/hour
- Service-restriction cost proxy/order
- Small ranking-action fixed cost

SLA and actual customer compensation are outside scope, so the order-level restriction cost is a planning proxy rather than a claimed accounting cost.

## Uncertainty

Monte Carlo validation perturbs:

- normal demand
- spike demand
- processing capacity
- route parcel capacity
- within-window arrival shape

## Scope exclusions

- Mid-mile transfers
- SLA measurement
- Individual-store vehicle routing
- Free-shipping-threshold optimization
- Actual proprietary data
