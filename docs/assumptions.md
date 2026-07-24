# v1.0 Assumptions and Scope

## Demand

- Baseline SPX orders: 800,000/day.
- Baseline channel mix: 75% Normal and 25% potential NDD.
- Fixed spike dates: 1/11, 2/2, 3/3, 4/4, 5/5, 6/18, 7/7, 8/8, 9/18, 10/10, 11/11, 12/12.
- Spike SPX demand ranges from 1.2M to 3.0M/day; spike NDD share is 10%.
- Wednesday and Saturday shipping-fee days have a 1.15 multiplier unless the date is already a spike day.
- Friday 14:00-23:00 demand is 80% of an ordinary weekday's same hours.

## Seller behavior

Weekday eligible parcels are modeled as:

- 20% same-day evening drop-off.
- 35% next-day daytime drop-off.
- 45% close to the deadline.

For daily optimization, the latter two shares are aggregated into the next eligible processing day. The simulation keeps their late-arrival shape.

- Saturday voluntary drop-off: 40%; the remainder rolls to Monday.
- Sunday voluntary drop-off: 10%; Sunday SOC processing is closed, so the total workload rolls to Monday.

## Network

- 2,400 stores.
- Average 700 parcel slots/store.
- Average 300 pickups/store/day and 1.75-day dwell time, giving an implied 75% mean occupancy.
- One truck carries 256 boxes × 5.5 parcels = 1,408 parcels/route.
- Each route covers 17-18 stores.
- First-mile inbound and last-mile outbound each have two separate dock turns; mid-mile is out of scope.

## SOCs

| SOC | Base capacity | Docks | Max overtime | Hourly overtime capacity |
|---|---:|---:|---:|---:|
| North | 140,000/day | 50 | 2 hours | 23,333/hour |
| South | 50,000/day | 25 | 2 hours | 8,333/hour |

Sunday processing capacity is zero.

## Decisions

- Global NDD ranking adjustment, available only on weekdays.
- It is assumed to be triggered at 09:00, effective at 10:00, and reduces post-10:00 NDD demand by 30%.
- Region-level NDD acceptance caps.
- Route counts by region.
- Overtime hours by SOC.

## Objectives and cost proxies

Hard constraints:

- Processing capacity cannot be exceeded.
- Truck and dock capacity cannot be exceeded.
- Overtime is capped at two hours per SOC/day.

Primary outcomes:

- Affected-demand rate.
- Operating and service-restriction cost.

Costs:

- NT$8,000 per route.
- NT$100,000 per overtime hour per SOC.
- NT$30 per affected potential NDD order as a service-restriction cost proxy.

The NT$30 is a portfolio modeling proxy. v1.0 does not claim that every restricted order is a measured late-delivery compensation event.

## Explicit exclusions

- Mid-mile exchange.
- SLA calculation.
- Free-shipping threshold optimization.
- Individual-store vehicle routing.
- Production data or confidential company logic.
