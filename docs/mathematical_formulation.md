# Mathematical Formulation

## Sets

- `t ∈ T`: order dates.
- `p ∈ P`: processing dates.
- `r ∈ R`: six geographic store clusters.
- `s ∈ S`: North and South SOCs.

## Parameters

- `D[t,r]`: potential NDD orders.
- `A[t,r]`: potential NDD orders after 10:00.
- `K[t,p]`: seller drop-off mapping from order date to processing date.
- `C[s]`: base processing capacity.
- `H[s]`: additional capacity per overtime hour.
- `Q`: parcel capacity per route (1,408).
- `L[s]`: dock route-slot limit.

## Decision variables

- `x[t,r] ≥ 0`: accepted NDD orders.
- `z[t] ∈ {0,1}`: global ranking intervention.
- `o[p,s] ∈ {0,1,2}`: SOC overtime hours.
- `v[p,r] ∈ Z+`: routes assigned to a region.

## Constraints

### Demand after ranking

`x[t,r] + 0.30 × A[t,r] × z[t] ≤ D[t,r]`

`z[t] = 0` on weekends.

### SOC processing

`Σr∈s Σt K[t,p]x[t,r] ≤ C[s] + H[s]o[p,s]`

### Route capacity

`Σt K[t,p]x[t,r] ≤ Qv[p,r]`

### Store coverage

`v[p,r] ≥ ceil(active stores[r] / 18)`

### Dock slots

`Σr∈s v[p,r] ≤ L[s]`

## Objective

The model minimizes a strategy-specific weighted sum of:

1. Route cost.
2. SOC overtime cost.
3. Service-restriction cost proxy.
4. Region-level NDD closure impact.
5. Lower-weight ranking impact.

Three configurations expose the trade-off frontier:

- `lowest_cost`
- `balanced`
- `lowest_customer_impact`
