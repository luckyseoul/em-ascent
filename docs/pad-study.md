# Pad study | Methods and review

[Decision summary](../README.md) · [Numerical inputs](../data/pad/inputs.json) · [Solver](../src/em_ascent/trade.py) · [Cash flows](../src/em_ascent/economics.py)

## 1. Keep the comparison fair

The counterfactual for a retrofit is continuing to operate the current mount. For a new pad it is building the same planned facility without assistance. The model values only propellant left in the farm, with a fixed upper stage and payload. It does not price avoided launches, delivered mass, faster turnaround, lower plume exposure or increased reuse.

| Input | Value | Basis |
|---|---:|---|
| Booster propellant / ship propellant | 3,650 / 1,600 t | [SpaceX vehicle specifications](https://www.spacex.com/vehicles/starship/) used as full loads |
| Engines, diameter and sea-level thrust | 33, 9 m, 80.8 MN | Same source, 8,240 tonne-force rounded |
| Booster dry / ship dry / payload | 275 / 125 / 100 t | Scenario values, no claim about V3 as flown |
| Booster propellant retained at cutoff | 175 t | Assumed, inside the 3,650 t load |
| Sea-level / vacuum specific impulse | 327 / 350 s | Inherited assumptions |
| Drag coefficient / oxygen-to-methane mass ratio | 0.45 / 3.62 | Inherited constants |
| Added hardware / incremental drag area | 1,000 kg / 0 m² | Transparent design targets with separate sweeps |
| Pulse bus / bus-to-shoes / recharge efficiency | 150 MW / 70% / 90% | Hypothetical electrical envelope, with two uncapped controls |

The starting sum is 5,750 t. The nominal baseline burns 3,475 t and retains 2,275 t at cutoff. Simulated cutoff occurs at 137.92 s, 76.84 km altitude and 47.01 km downrange, with velocity (1,070.01, 1,539.01) m/s. The [Flight 16 timeline](https://www.spacex.com/launches/starship-flight-16/) places most-engines cutoff near 138 s and hot staging near 140 s. This checks only the timescale. A constant-flow model without throttle buckets or staging cannot recover the actual reserve from those times.

Let H be new dry mass on the booster, S the propellant offload, D booster dry mass and R original reserve. Set k = R/D. Raising reserve by kH preserves the ideal mass ratio (D + R)/D for a booster that would spend the whole reserve returning. It is a sensitivity assumption. Landing dynamics, residuals, boostback, boil-off and catch constraints remain separate.

- Initial mass changes by H − S. Extra reserve stays inside the loaded propellant.
- Cutoff mass increases by (1 + k)H. Propellant burned on ascent falls by S + kH.
- Only S earns money. When S = H, gross liftoff weight is unchanged. When S = 0, the mass penalty has used the entire propellant benefit.

The [mass crossings](../data/pad/limits.csv) solve these conditions directly using the same trajectory constraints. For the retrofit they occur at 2.390 and 2.700 t. The extended new pad crosses at 4.513 and 5.026 t. If gross weight cannot rise, use the smaller number. A carriage staying on the ground avoids carrying that mass to cutoff but still needs acceleration, stopping, heat rejection and a safe separation path. The modeled force is net force on the vehicle. Any actuator delivering the same force history with the same airborne mass and drag would produce the same trajectory. An electromagnetic drive still has to beat mechanical or hydraulic alternatives on all-in cost, control, reliability and packaging.

## 2. Trajectory and electrical accounting

[The integrator](../src/em_ascent/starship_assist.py) uses a flat, nonrotating Earth, constant g = 9.80665 m/s², no wind or lift, and an exponential continuation above an 11 km troposphere. Density and pressure come from the same atmosphere function. The simplified atmosphere is most useful for differential comparisons. Full engine thrust is present at clamp release.

For positive propellant flow q = T₀/(g Isp₀), mass is m(t) = m(0) − qt. The thrust T(h) interpolates between sea-level and vacuum values using 1 − p(h)/p₀. See [NASA Glenn on specific impulse](https://www1.grc.nasa.gov/beginners-guide-to-aeronautics/specific-impulse/). Drag opposes the velocity vector with magnitude ρ|v|²(CdA + ΔCdA)/2.

The vertical force at speed v during the stroke is

$$
F(v)=\min(F_{\max},\eta P_{\mathrm{bus}}/v).
$$

At rest use the force limit. Release terminates this integration segment exactly at the stroke height. The second segment has zero assist and ends at the analytic ascent burn time. The model integrates impulse ∫F dt and work ∫Fv dt. Constant-force work must equal force times stroke. In the capped case, using peak force times total stroke would overstate the energy.

Bus energy equals work divided by drive efficiency. Purchased kWh equal bus MJ divided by 3.6 and by charge efficiency. The retrofit requires 286 MJ at the bus, the compact pad 418 MJ and the extended pad 746 MJ. A 150 MW pulse is not a 150 MW utility interconnect. At zero speed this ideal work model also predicts zero electrical draw under load. Real winding, holding, conversion, cooling, parasitic and standby losses need measured profiles.

For context, [General Atomics reported 60 MJ and 60 MW](https://www.ga.com/emals-motor-generator-passes-acceptance-testing) from one motor generator in an acceptance test. Energy and peak power are distinct requirements. That result cannot establish the equipment count, price, duty cycle or survivability here. [NASA's magnetic launch assist study](https://ntrs.nasa.gov/citations/20000068443) provides historical context for a different mission and speed range.

### Terminal comparison

The thrust elevation is vertical to 200 m, falls linearly with height to 65° at 8 km, then holds. Commanded elevation differs from the flight-path angle. Two smooth trim terms a sin²(πu) and b sin²(πu) act in the 8–35 km and 35–80 km bands, with u the fractional height within that band. The function is zero outside each band. If cutoff comes before 80 km, a trim can still be active at cutoff.

The solver varies S, a and b to match unassisted altitude, horizontal velocity and vertical velocity at each flight's own ascent cutoff. It checks the residual after flying the result again, rejects negative offload, and screens out trim amplitudes over 6°. That cap is a numerical screen, with no claim of guidance authority. Nominal retrofit and extended trims are about half a degree. A 1 N control run over 40 m with no added hardware gives less than 20 g of offload. The output is a feasible local solution to these equations. Neither global optimality nor uniqueness has been established.

**Downrange, time, attitude and booster mass remain different.** Equal altitude and velocity match specific mechanical energy and direction in this planar model. Orbital insertion, acceptable staging corridors and recovery remain unverified. A trial that also demanded identical downrange with three steering corrections did not establish a solution for the 1 t cases. The study excludes that claim. Verify a common mission, structural limits and allowed position differences in a higher-fidelity model before crediting any savings.

### Independent vertical check

[The second solver](../src/em_ascent/vertical_check.py) uses √height as its independent variable and assumes zero airborne additions. Full thrust through the stroke is followed by a constant throttle fraction u to 200 m, scaling thrust and propellant flow together. Solve for S and u to match velocity and mass there. Horizontal position and velocity are zero in both flights. From that common state, resuming the same full-thrust altitude program gives the same subsequent point-mass trajectory up to a time shift.

| Case | Offload | Post-release throttle | Lead at 200 m |
|---|---:|---:|---:|
| Retrofit | 15.65 t | 98.41% | 0.54 s |
| Compact new | 24.70 t | 97.68% | 0.87 s |
| Extended new | 30.22 t | 93.37% | 1.03 s |

This independently tests the physical mechanism. It uses a different control policy and ideal instantaneous throttling. Do not subtract hardware from these values or substitute them for the cutoff study.

For constant force, a hand check freezes mass in the acceleration and drops drag. With gate height G, stroke L, initial unassisted acceleration a, booster thrust T and mass M, write V = √(2aG) and w = √(2L(a + F/M)). Equal work gives u = 1 − FL/[T(G − L)]. The shorter engine-on time and lower flow after release give

$$
S \approx q\left[\frac{2G}{V}-\frac{2L}{w}-u\frac{2(G-L)}{V+w}\right].
$$

The 5 MN × 40 m case gives 15.72 t by hand versus 15.65 t integrated. The approximation also agrees within 0.8% on the 5 MN × 10 m and uncapped 10 MN × 100 m checks. For a binding power limit the constant-force formula does not apply.

## 3. Evidence and sensitivity

The original [speed-only grid](../data/starship_assist_grid.json) is retained separately. In the old routine a 200 m gate could return nearly 800 t with a speed mismatch of about 11 m/s because bisection lacked a sign check. At 10 km the routine missed a crossing with the opposite sign. The revised routine checks the event, bracket and residual. An unmatched row means the search did not establish a match. The original atmosphere also held density constant above 40 km and abruptly removed pressure at 20 km. The revised historical reference returns 14.913 t and roughly 2,633 m/s at cutoff.

| Change from central case | 40 m retrofit | 100 m new | Interpretation |
|---|---:|---:|---|
| No added flight mass | 19.64 t | 38.56 t | Upper comparison in this mass sweep |
| 1 t carried | 12.66 t | 31.69 t | Includes reserve penalty |
| 2 t carried | 5.35 t | 24.49 t | Reinforcement can erase much of the retrofit gain |
| 1 t and +1 m² drag area | 10.84 t | 29.90 t | Constant effective drag increment |
| 1 t and 50% drive efficiency | 11.90 t | 25.65 t | Lower available force at fixed bus power |
| 1 t and 85% drive efficiency | 12.66 t | 35.27 t | Retrofit is already force-limited |

- [Flights](../data/pad/flights.csv) give mass accounting, trim, signed position and velocity differences, release, pulse, work and recharge data. The equal-bus controls are 5 and 10 MN at each of 40 and 100 m. The 3.2 MN constant drive uses 146.2 MW at 100 m and saves 13.18 t. The uncapped 10 MN control uses 510.8 MW.
- [Refinement and vertical checks](../data/pad/checks.csv) compare maximum step sizes of 2 and 0.5 s, tightening relative and absolute tolerances from 2×10⁻¹⁰ to 2×10⁻¹². All seven 1 t solutions move by less than 0.01 kg under this refinement. The accepted residual limits are 0.02 m altitude and 0.0002 m/s velocity norm. Numerical precision says little about model uncertainty.
- [Stress cases](../data/pad/sensitivity.csv) evaluate all combinations of 225/325 t dry booster, 95/105% thrust at fixed specific impulse, 100/250 t reserve and 55/75° final thrust elevation. The reserve multiplier updates with each case. All 16 pairs solved. The greatest absolute downrange shift is about 667 m. These scenarios do not bound all operating conditions.
- [Drag sweep](../data/pad/drag.csv) uses constant increments of 0.5, 1, 2 and 4 m² through cutoff. The base CdA is 28.63 m². External fittings may also create moments, heating and transonic effects.

## 4. Pricing a decision

All amounts are incremental, constant dollars. The default oxygen and methane costs are scenario inputs, not SpaceX procurement data. A [NASA cryogenic supply award](https://www.nasa.gov/news-release/nasa-awards-contracts-for-acquisition-of-liquid-nitrogen-oxygen/) combines products and facilities and does not establish a local marginal oxygen price. Replace the examples with the avoidable delivered or onsite production cost. [EIA Electric Power Annual, Table 2.10](https://www.eia.gov/electricity/annual/table.php?t=epa_02_10) gives the Texas 2025 industrial average of 6.35 cents/kWh. Demand charges and storage replacement require a separate estimate.

For annual assisted launches N, per-flight margin B, yearly fixed spend A, one-time lost operations D, installation premium C, real discount r and years Y, use

$$
B=S\frac{3.62p_{O_2}+p_{CH_4}}{4.62}-E_{grid}p_e-c_{service},\qquad
K=\sum_{j=1}^{Y}(1+r)^{-j},\qquad
\mathrm{NPV}=K(NB-A)-D-C.
$$

The supported premium is C at zero NPV. At positive margin the break-even cadence is [A + (D + C)/K]/B, rounded up for whole flights. The calculator defaults to 100 assists per year and a hypothetical $10M premium. At zero upkeep and downtime this premium requires 496 assists per year on the retrofit, 268 on the compact pad or 199 on the extended pad.

The [FAA's Boca Chica project page](https://www.faa.gov/space/stakeholder_engagement/spacex_starship) describes a completed environmental review for up to 25 annual orbital launches and a proposed two-phase expansion to 100 and 456. Those are site-level scenarios. They confer no entitlement to the modeled cadence. Use only actual assist-capable missions on the relevant pad. Account for skipped assists, downtime and carried hardware on other flights separately. Avoid charging the same lost launch twice.

**Example with a service burden.** At 100 assists per year and the central prices, the $100,000/year plus $500/assist case leaves about $233,303 for a retrofit after a $500,000 outage, or $3,764,310 for the extended pad with no outage. Thus a hypothetical $3M new-pad premium would clear by $764,310, while $5M would miss by $1,235,690. The example sets a purchasing threshold. There is no costed design yet.

[Economics](../data/pad/economics.csv) · [Paired comparisons](../data/pad/paired.csv) · [Half, central and double prices with service and efficiency cases](../data/pad/cost_cases.csv)

## 5. What would justify a field trial?

| Evidence needed | Existing pad | Purpose-built pad |
|---|---|---|
| Structural load and mass | Survey the 40 m swept volume, moving disconnects and catch envelope. Verify fatigue and local load reversal before assuming old restraint points can push. | Compare an independent load path over 40 m with the 100 m extension. The stronger drive doubles peak force. Quantify foundation, alignment and service access separately. |
| Airborne hardware | Weigh shoes, reinforcement, shielding and fasteners. The equal-gross crossing is 2.39 t in the central case. | The compact and extended crossings are 3.62 and 4.51 t. For equal fuel-minus-energy value against a 1 t compact option, the extended kit must stay below about 2.13 t. |
| Pulse and reliability | Measure delivered impulse and bus energy under representative loading. Include heating, recharge, inspection and replacement time. | Verify the force taper under a measured bus limit. A longer guide must earn the additional cost with repeatable, useful impulse. |
| Thermal and fault evidence | Establish plume, debris, water and disconnect compatibility, including a stalled or asymmetric device. | Demonstrate separation, independent protection, carriage recovery where applicable and unobstructed flight and catch volumes. |
| Mission and financial evidence | Demonstrate an acceptable mission after partial or missing assist, or a credible abort disposition. Price outage and the fleet-wide cost of carrying fittings. | Require paired trajectory, staging and recovery validation plus separate conventional and assisted bids. Include common integration and qualification costs once. |

**First decision.** Instrument a nonflight load-path demonstrator and obtain a weighed interface concept plus a costed install plan before proposing a live-pad test. A fully fueled baseline lifting off under its own power does not show that an offloaded vehicle can finish its mission after assist loss. A physical or operational failure on any of the rows above can outweigh favorable energy economics.

## Reproduction notes

Run the [top-level commands](../README.md#reproduce-the-study). The legacy grid can be separately regenerated on Linux with `python -m em_ascent.starship_assist`. The earlier `src/figures.py` and animation depict the historical example. The current charts and single-file calculator are generated by `tools/render.py`. The calculator reprices discrete solved flights and never interpolates beyond them.

For a custom comparison after installing the package, use

```python
from em_ascent.economics import Costs, evaluate
from em_ascent.trade import Pad, match

pad = Pad("custom", force_mn=10, stroke_m=40, bus_limit_mw=150)
flight = match(pad, hardware_kg=1000, extra_cda_m2=1)
case = Costs(flights_per_year=100, capex_usd=3e6, fixed_usd_year=100000,
             variable_usd=500, usd_kwh=.0635)
print(flight)
print(evaluate(flight["offload_kg"], flight["grid_kwh"], case))
```
