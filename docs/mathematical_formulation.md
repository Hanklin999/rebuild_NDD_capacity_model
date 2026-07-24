# Mathematical formulation — v1.1

## Indices

- `d`: order date
- `p`: processing date
- `r`: county/region category
- `s`: SOC (`north`, `south`)

## Decision variables

- `x[d,r] ≥ 0`: accepted NDD orders
- `z[d] ∈ {0,1}`: global weekday ranking action
- `o[p,s] ∈ {0,…,max_ot[s]}`: SOC overtime hours
- `q[p,r] ∈ Z+`: route count

## Demand availability

Accepted demand cannot exceed potential demand after the ranking intervention:

```text
x[d,r] + reduction_rate × post_effective_hour_demand[d,r] × z[d]
≤ potential_ndd[d,r]
```

## Processing capacity

```text
Σ(d,r mapped to s) flow_weight[d,p] × x[d,r]
≤ base_capacity[p,s] + hourly_ot_capacity[s] × o[p,s]
```

Sunday processing capacity and overtime are zero.

## Route parcel capacity

```text
Σd flow_weight[d,p] × x[d,r]
≤ boxes_per_truck × parcels_per_box × q[p,r]
```

## Store coverage

```text
q[p,r] ≥ ceil(store_count[r] × active_store_rate / stores_per_route_max)
```

## SOC route limit

For each SOC:

```text
route_limit[s] = min(
  docks[s] × inbound_turns[s],
  docks[s] × outbound_turns[s],
  available_trucks[s] × routes_per_truck_per_day[s],
  max_routes_per_day[s]
)
```

and:

```text
Σ(r mapped to s) q[p,r] ≤ route_limit[s]
```

## Objective

The optimizer minimizes:

```text
route cost
+ SOC overtime cost
+ service-restriction cost proxy
+ strategy-specific customer-impact weights
+ ranking-action cost
```

The three strategy presets adjust the customer-impact weights while preserving the same hard constraints.
