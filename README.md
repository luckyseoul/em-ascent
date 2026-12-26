# EM Ascent · Starship launch assist

**How much is the first few seconds of a launch worth?** A ground drive pushes a Super Heavy–class stack while the engines run. After release the vehicle flies on its own. The trade is between propellant left on the ground and the cost, mass and operating burden of the assist system.

**The best first experiment is a short, high-force drive.** In this model, 10 MN over 40 m saves **23.5 t** per launch, beating 5 MN over 100 m (**21.4 t**) on **33% less grid energy**. Both fit the same modeled 150 MW pulse limit. The shorter option doubles the initial interface force. Demonstrating a light, repeatable load path is the deciding test.

![Five launch assist cases and their capital ceilings](docs/figures/pad-trade.svg)

Independent concept study by Nicholas Dean Perry. The results are conditional simulations. Neither pad is qualified, and there is no supplier bid. [Assumptions, equations and evidence](docs/pad-study.md) · [Flight results](data/pad/flights.csv) · [Cost cases](data/pad/cost_cases.csv) · [Run the calculator](#reproduce-the-study)

## What to build around

| | Retrofit | Compact new pad | Extended new pad |
|---|---:|---:|---:|
| Peak force × stroke | 5 MN × 40 m | 10 MN × 40 m | 10 MN × 100 m |
| Net propellant offload | 12.66 t | 23.49 t | 31.69 t |
| Pulse duration | 3.91 s | 3.65 s | 5.83 s |
| Delivered impulse | 19.55 MN·s | 30.30 MN·s | 38.78 MN·s |
| Peak bus power | 147.4 MW | 150 MW | 150 MW |
| Grid energy with losses | 88 kWh | 129 kWh | 230 kWh |
| Extra flight mass at unchanged liftoff weight¹ | 2.39 t | 3.62 t | 4.51 t |
| Downrange shift at cutoff | +264 m | +259 m | +246 m |
| Fuel value less electricity per assist | $2,357 | $4,375 | $5,898 |

Each run keeps the same 100 t payload, matches cutoff altitude and both velocity components, and charges 1 t of airborne hardware plus 0.636 t of extra recovery reserve. The initial stack before assist modifications is 5,750 t. The base cases assume no added drag. Offload measures reduced propellant purchases. It gives no direct payload credit.

¹ This separate [mass sensitivity](data/pad/limits.csv) raises carried hardware until the offload just compensates for it. It says nothing about allowable local loads.

**Retrofit.** Start with the pad survey. A 10 m powered hold-down stroke saves just 2.98 t. A separate 40 m pusher at the same force saves 12.66 t. Clearance, reversed load paths, plume exposure, disconnects, catch operations and outage costs could rule out both. The earlier tower rail remains a sketch with no assumed capacity. [SpaceX's Pad 2 description](https://www.spacex.com/updates/starship-testing-may-2026) supersedes the earlier plate-only assumption.

**New pad.** Compare the assist premium against an otherwise equivalent conventional pad already being built. Start with the compact case and reserve a path to extend it. At 100 assists per year, the extra 60 m buys 8.20 t per assist and just **$1.30M** of additional discounted value before extra upkeep. If the 100 m option needs 2.13 t of flight hardware while the compact version needs 1 t, their propellant-minus-electricity margins are equal. [Paired comparisons](data/pad/paired.csv)

![Modeled force and pulse bus power versus height](docs/figures/pad-pulse.svg)

At low speed the new drive delivers its full force. As the vehicle accelerates, power becomes the limit. Holding 10 MN through 100 m would raise offload to 48.81 t and peak electrical demand to **511 MW**. The capped version keeps 65% of that offload at 29% of the peak power. At exactly the retrofit's 147.37 MW peak the extended case still saves 31.36 t.

## Does it pay?

The maximum **incremental investment** is the present value of propellant savings net of electricity, upkeep and lost operations. For the retrofit, include the entire modification. For a new pad, include everything the assist adds to ordinary construction. Exclude the normal pad cost only if the pad would be built anyway.

| Actual assists per year on one pad | Retrofit | Compact new | Extended new |
|---|---:|---:|---:|
| 25 | $0.50M | $0.94M | $1.26M |
| 100 | $2.02M | $3.74M | $5.05M |
| 456 | $9.20M | $17.07M | $23.02M |

These optimistic ceilings assume 15 years, 8% real discount, $0.10/kg oxygen, $0.50/kg methane and $0.0635/kWh, with zero upkeep and zero outage. The prices are examples. The [FAA site-level scenarios](https://www.faa.gov/space/stakeholder_engagement/spacex_starship) provide context for the rates. The higher rates are proposals. No single-pad utilization is guaranteed.

**Put a price on disruption.** At 100 assists per year, charge $100,000/year plus $500/assist and a one-time $500,000 retrofit outage. The retrofit ceiling falls to **$0.23M**. The extended new pad, with the same upkeep and no existing-pad outage, supports **$3.76M**. At a hypothetical $10M premium, neither pays at this cadence. A bid above the ceiling needs independently verified additional benefits.

## What holds up

- Across [16 paired stress cases](data/pad/sensitivity.csv), the 40 m retrofit saves 6.22–19.18 t and the 100 m capped design saves 21.57–43.73 t. These are finite scenarios, with no probability weights.
- [One extra square metre of drag area](data/pad/drag.csv) cuts those central estimates to 10.84 t and 29.90 t. The estimate is sensitive to what flies.
- A separate [vertical calculation](src/em_ascent/vertical_check.py) rejoins the unassisted flight at 200 m with the same mass and velocity. It assumes no extra flight hardware and a brief ideal throttle reduction. It returns 15.65 t and 30.22 t under that distinct policy.
- The [original 5,300 t study](https://github.com/luckyseoul/em-ascent/blob/534e54346aa372cba856f0ccbaefe0168c795de4/README.md) reproduces at 14.91 t for 5 MN × 40 m under a speed-only match. Its two propellant loads leave just 50 t for both dry stages and payload. The [legacy grid](data/starship_assist_grid.json) and [animation](docs/figures/launch-compare.gif) remain historical comparisons.

## Reproduce the study

Use Python 3.11+ from the repository root. The HTML calculator uses the checked-in flight table and runs offline. Change flight inputs in [the model](src/em_ascent/trade.py) and rerun the study to generate new trajectories.

```bash
python -m pip install -e '.[test]'
python -m pytest -q
python -m em_ascent.study
python tools/render.py
```

Open `outputs/EM-Ascent.html` in a browser. Select hardware, actual assists per year, installation premium, downtime and service costs. The calculator reports break-even cadence and the extra value per launch required to close a funding gap.

The [methods and test plan](docs/pad-study.md) detail the model limits and measurements needed before a build decision. The prior small-rocket tube work in [design/graph.json](design/graph.json) is a separate experiment.

[MIT](LICENSE) · Copyright 2026 Nicholas Dean Perry
