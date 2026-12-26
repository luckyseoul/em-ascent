"""Incremental cash flows against an equivalent pad without assist.

All prices are illustrative constant USD, not vendor quotes. Upfront costs
occur at year zero. Equal operating cash flows arrive at each year-end.
No payload revenue, residual value, avoided launches or tax credit is assumed.
"""

import math
from dataclasses import dataclass, fields
from numbers import Real

OF = 3.62  # oxygen to methane mass ratio


def _finite(value: float) -> bool:
    return isinstance(value, Real) and not isinstance(value, bool) and math.isfinite(value)


@dataclass(frozen=True)
class Costs:
    """Default screen omits downtime and O&M. Supply both for a project case."""

    flights_per_year: float = 25  # actual assisted flights on this pad
    capex_usd: float = 10e6  # retrofit or incremental new-build premium
    downtime_usd: float = 0  # one-time opportunity cost at installation
    fixed_usd_year: float = 0
    variable_usd: float = 0  # per assist, excluding purchased electricity
    usd_kwh: float = 0.08
    lox_usd_kg: float = 0.10
    ch4_usd_kg: float = 0.50
    discount: float = 0.08  # real annual rate
    years: int = 15

    def __post_init__(self) -> None:
        if type(self.years) is not int or self.years < 1:
            raise ValueError("years must be a positive integer")
        for field in fields(self):
            value = getattr(self, field.name)
            if not _finite(value) or value < 0:
                raise ValueError(f"{field.name} must be finite and nonnegative")


def evaluate(offload_kg: float, grid_kwh: float, costs: Costs = Costs()) -> dict[str, float | None]:
    """Value net propellant offload (negative for a penalty) per assisted flight.

    grid_kwh is purchased energy per assist including losses. max_capex_usd
    is signed so a deficit before capital spending remains visible. Break-even
    cadence is continuous, or None if no positive cadence pays. required_extra_usd
    is the minimum additional benefit per assist, undefined at zero cadence.
    """
    if not _finite(offload_kg):
        raise ValueError("offload_kg must be finite")
    if not _finite(grid_kwh) or grid_kwh < 0:
        raise ValueError("grid_kwh must be finite and nonnegative")

    n, r = costs.flights_per_year, costs.discount
    factor = -math.expm1(-costs.years * math.log1p(r)) / r if r else float(costs.years)
    fuel = offload_kg * (OF * costs.lox_usd_kg + costs.ch4_usd_kg) / (1 + OF)
    power = grid_kwh * costs.usd_kwh
    margin = fuel - power - costs.variable_usd
    annual = n * margin - costs.fixed_usd_year
    ceiling = annual * factor - costs.downtime_usd
    burden = costs.fixed_usd_year + (costs.capex_usd + costs.downtime_usd) / factor
    if margin > 0:
        cadence = burden / margin
    else:
        cadence = 0.0 if margin == burden == 0 else None
    return {
        "propellant_usd": fuel,
        "electricity_usd": power,
        "margin_usd": margin,
        "annual_net_usd": annual,
        "pv_factor": factor,
        "npv_usd": ceiling - costs.capex_usd,
        "max_capex_usd": ceiling,
        "breakeven_flights_year": cadence,
        "required_extra_usd": max(0.0, burden / n - margin) if n else None,
    }
